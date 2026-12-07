-- Disposable database only. The synthetic ledger is not a source for any media/AI gate.
CREATE SCHEMA abc_consent_lab;
REVOKE ALL ON SCHEMA abc_consent_lab FROM PUBLIC;
CREATE ROLE abc_consent_lab_broker NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS;
CREATE ROLE abc_consent_lab_runtime NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS;
GRANT USAGE ON SCHEMA abc_consent_lab TO abc_consent_lab_broker,abc_consent_lab_runtime;
GRANT USAGE ON SCHEMA abc TO abc_consent_lab_broker;

CREATE TABLE abc_consent_lab.bindings (
  session_id uuid PRIMARY KEY REFERENCES abc.sessions,
  tenant_id text NOT NULL, branch_id text NOT NULL, client_id text NOT NULL,
  specialist text NOT NULL, client_actor text NOT NULL CHECK(client_actor LIKE 'consent-lab-client-%'),
  reviewer text NOT NULL CHECK(reviewer LIKE 'consent-lab-reviewer-%'),
  enabled boolean NOT NULL DEFAULT true,
  CHECK (specialist<>client_actor AND specialist<>reviewer AND client_actor<>reviewer)
);
CREATE TABLE abc_consent_lab.evidence (
  evidence_id uuid PRIMARY KEY,
  receipt_order bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
  session_id uuid NOT NULL REFERENCES abc_consent_lab.bindings,
  purpose text NOT NULL CHECK(purpose IN ('CAPTURE','AI_PROCESSING','PREVIEW_STORAGE')),
  disclosure text NOT NULL CHECK(disclosure='synthetic-consent.1'),
  ack_actor text NOT NULL,
  ack_at timestamptz NOT NULL,
  digest bytea NOT NULL CHECK(octet_length(digest)=32),
  status text NOT NULL CHECK(status IN ('PENDING_VERIFICATION','ACTIVE','REJECTED','WITHDRAWN')),
  valid_until timestamptz,
  CHECK (status<>'ACTIVE' OR valid_until IS NOT NULL)
);
CREATE INDEX consent_lab_receipts ON abc_consent_lab.evidence(session_id,purpose,receipt_order DESC);
CREATE TABLE abc_consent_lab.audit (
  audit_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  evidence_id uuid NOT NULL REFERENCES abc_consent_lab.evidence,
  action text NOT NULL CHECK(action IN ('ACK','APPROVE','REJECT','WITHDRAW')),
  actor text NOT NULL,
  at timestamptz NOT NULL
);

GRANT SELECT ON abc_consent_lab.bindings TO abc_consent_lab_broker;
GRANT SELECT,INSERT,UPDATE(status,valid_until) ON abc_consent_lab.evidence TO abc_consent_lab_broker;
GRANT SELECT,INSERT ON abc_consent_lab.audit TO abc_consent_lab_broker;
GRANT USAGE ON SEQUENCE abc_consent_lab.evidence_receipt_order_seq TO abc_consent_lab_broker;
GRANT SELECT (session_id,tenant_id,branch_id,client_id,specialist_id,appointment_id)
  ON abc.sessions TO abc_consent_lab_broker;
GRANT SELECT (issuer,subject,tenant_id,branch_id,role,active) ON abc.memberships TO abc_consent_lab_broker;
CREATE POLICY synthetic_lab_membership ON abc.memberships FOR SELECT TO abc_consent_lab_broker
 USING (active AND role='SPECIALIST' AND issuer=current_setting('abc.lab_issuer',true)
   AND subject=current_setting('abc.lab_subject',true));
CREATE POLICY synthetic_lab_bound_sessions ON abc.sessions FOR SELECT TO abc_consent_lab_broker
 USING (appointment_id IS NOT NULL AND EXISTS (
   SELECT 1 FROM abc_consent_lab.bindings b WHERE b.enabled AND b.session_id=sessions.session_id
    AND (b.tenant_id,b.branch_id,b.client_id,b.specialist)=
        (sessions.tenant_id,sessions.branch_id,sessions.client_id,sessions.specialist_id)
    AND current_setting('abc.lab_subject',true) IN (b.specialist,b.client_actor,b.reviewer)
 ));

CREATE FUNCTION abc_consent_lab.transition(
  intent text, sid uuid, use_purpose text, ref uuid, disclosure_version text
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE
  who text:=current_setting('abc.lab_subject',true);
  b abc_consent_lab.bindings;
  e abc_consent_lab.evidence;
  stamp timestamptz;
  effective text;
  hash bytea;
BEGIN
  IF current_setting('abc.lab_issuer',true) IS DISTINCT FROM 'https://calendar.example.test/realm'
     OR NOT pg_has_role(session_user,'abc_consent_lab_runtime','USAGE') THEN
    RAISE EXCEPTION 'consent_lab_denied';
  END IF;
  IF sid IS NULL OR intent IS NULL OR intent NOT IN ('STATUS','CHECK','ACK','APPROVE','REJECT','WITHDRAW')
     OR use_purpose IS NULL OR use_purpose NOT IN ('CAPTURE','AI_PROCESSING','PREVIEW_STORAGE') THEN
    RAISE EXCEPTION 'consent_lab_invalid';
  END IF;

  -- Serialize reads and writes for one session/purpose only.
  PERFORM pg_advisory_xact_lock(hashtextextended(jsonb_build_array(sid,use_purpose)::text,710007));
  SELECT lab.* INTO b FROM abc_consent_lab.bindings lab
     JOIN abc.sessions s ON s.session_id=lab.session_id
     WHERE lab.session_id=sid AND lab.enabled;
  IF NOT FOUND OR (
      CASE intent
        WHEN 'STATUS' THEN who IN (b.client_actor,b.reviewer,b.specialist)
        WHEN 'CHECK' THEN who=b.specialist
        WHEN 'ACK' THEN who=b.client_actor
        WHEN 'WITHDRAW' THEN who=b.client_actor
        ELSE who=b.reviewer
      END) IS DISTINCT FROM true THEN
    RAISE EXCEPTION 'consent_lab_denied';
  END IF;
  IF who=b.specialist AND NOT EXISTS (SELECT 1 FROM abc.memberships m
     WHERE m.tenant_id=b.tenant_id AND m.branch_id=b.branch_id) THEN
    RAISE EXCEPTION 'consent_lab_denied';
  END IF;
  stamp:=clock_timestamp();

  SELECT * INTO e FROM abc_consent_lab.evidence
   WHERE session_id=sid AND purpose=use_purpose
   ORDER BY receipt_order DESC LIMIT 1;
  effective:=CASE
    WHEN e.evidence_id IS NULL THEN 'MISSING'
    WHEN e.status='PENDING_VERIFICATION' AND e.ack_at+interval '15 minutes'<=stamp THEN 'EXPIRED'
    WHEN e.status='ACTIVE' AND e.valid_until<=stamp THEN 'EXPIRED'
    ELSE e.status END;

  IF intent<>'WITHDRAW' AND effective IN ('PENDING_VERIFICATION','ACTIVE') THEN
    hash:=sha256(convert_to(jsonb_build_array(e.evidence_id,e.session_id,b.tenant_id,b.branch_id,b.client_id,e.purpose,
                   e.disclosure,e.ack_actor,extract(epoch FROM e.ack_at))::text,'UTF8'));
    IF e.ack_actor<>b.client_actor OR e.digest<>hash OR (effective='ACTIVE' AND NOT EXISTS(
        SELECT 1 FROM abc_consent_lab.audit a WHERE a.evidence_id=e.evidence_id
          AND a.action='APPROVE' AND a.actor=b.reviewer)) THEN
      RAISE EXCEPTION 'consent_lab_denied';
    END IF;
  END IF;

  IF intent='ACK' THEN
    IF ref IS NULL OR disclosure_version IS DISTINCT FROM 'synthetic-consent.1' THEN
      RAISE EXCEPTION 'consent_lab_invalid';
    END IF;
    IF e.evidence_id IS DISTINCT FROM ref THEN
      IF effective IN ('PENDING_VERIFICATION','ACTIVE') THEN RAISE EXCEPTION 'consent_lab_conflict'; END IF;
      hash:=sha256(convert_to(jsonb_build_array(ref,sid,b.tenant_id,b.branch_id,b.client_id,use_purpose,
                      disclosure_version,who,extract(epoch FROM stamp))::text,'UTF8'));
      INSERT INTO abc_consent_lab.evidence(evidence_id,session_id,purpose,disclosure,ack_actor,ack_at,digest,status)
        VALUES(ref,sid,use_purpose,disclosure_version,who,stamp,hash,'PENDING_VERIFICATION')
        RETURNING * INTO e;
      INSERT INTO abc_consent_lab.audit(evidence_id,action,actor,at) VALUES(ref,intent,who,stamp);
      effective:=e.status;
    END IF;
  ELSIF intent IN ('APPROVE','REJECT','WITHDRAW') THEN
    IF ref IS NULL OR e.evidence_id IS DISTINCT FROM ref THEN RAISE EXCEPTION 'consent_lab_conflict'; END IF;
    IF intent='APPROVE' AND effective='ACTIVE' THEN
      -- Lost response retry, never extends lifetime.
      NULL;
    ELSIF (intent='REJECT' AND effective='REJECTED') OR (intent='WITHDRAW' AND effective='WITHDRAWN') THEN
      NULL;
    ELSE
      IF (intent IN ('APPROVE','REJECT') AND effective<>'PENDING_VERIFICATION')
          OR (intent='WITHDRAW' AND effective NOT IN ('PENDING_VERIFICATION','ACTIVE')) THEN
        RAISE EXCEPTION 'consent_lab_conflict';
      END IF;
      UPDATE abc_consent_lab.evidence SET
         status=CASE intent WHEN 'APPROVE' THEN 'ACTIVE' WHEN 'REJECT' THEN 'REJECTED' ELSE 'WITHDRAWN' END,
         valid_until=CASE WHEN intent='APPROVE' THEN stamp+interval '1 hour' ELSE valid_until END
       WHERE evidence_id=ref RETURNING * INTO e;
      INSERT INTO abc_consent_lab.audit(evidence_id,action,actor,at) VALUES(ref,intent,who,stamp);
      effective:=e.status;
    END IF;
  END IF;

  RETURN jsonb_strip_nulls(jsonb_build_object(
     'purpose',use_purpose,'status',effective,'evidence_id',e.evidence_id,
    'disclosure_version',e.disclosure,'actor_mode',CASE
      WHEN who=b.client_actor THEN 'CLIENT' WHEN who=b.reviewer THEN 'REVIEWER' ELSE 'SPECIALIST' END,
    'evidence_verified',effective='ACTIVE','execution_authorized',false,'synthetic_only',true));
END $$;
ALTER FUNCTION abc_consent_lab.transition(text,uuid,text,uuid,text) OWNER TO abc_consent_lab_broker;
REVOKE ALL ON FUNCTION abc_consent_lab.transition(text,uuid,text,uuid,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION abc_consent_lab.transition(text,uuid,text,uuid,text) TO abc_consent_lab_runtime;
