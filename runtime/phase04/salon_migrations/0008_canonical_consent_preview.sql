-- Deliberately outside managed staging migrations. Only disposable integration.
BEGIN;
SET LOCAL search_path=pg_catalog,abc_calendar,public;
ALTER TABLE abc_consent_lab.bindings ADD COLUMN canonical_candidate boolean NOT NULL DEFAULT false;
ALTER TABLE abc.consent_evidence ADD COLUMN synthetic_salon_sample boolean NOT NULL DEFAULT false;
ALTER TABLE abc.consent_evidence ADD CONSTRAINT salon_sample_single_purpose CHECK(
 NOT synthetic_salon_sample OR purpose=ARRAY['CAPTURE']::text[] OR purpose=ARRAY['AI_PROCESSING']::text[] OR purpose=ARRAY['PREVIEW_STORAGE']::text[]
);

-- A legacy live bundle still occupies the entire session. Only
-- explicitly marked lab singleton receipts can hold independent purpose slots.
DROP INDEX abc.one_live_consent_per_session;
ALTER TABLE abc.consent_evidence ADD CONSTRAINT one_live_consent_per_purpose
 EXCLUDE USING gist (session_id WITH =,
   (CASE WHEN NOT synthetic_salon_sample THEN int4range(NULL,NULL)
         WHEN purpose=ARRAY['CAPTURE']::text[] THEN int4range(1,2)
         WHEN purpose=ARRAY['AI_PROCESSING']::text[] THEN int4range(2,3)
         ELSE int4range(3,4) END) WITH &&)
 WHERE (status IN ('PENDING_VERIFICATION','ACTIVE'));

CREATE ROLE abc_salon_consent_projector NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS;
GRANT USAGE ON SCHEMA abc,abc_consent_lab TO abc_salon_consent_projector;
GRANT SELECT ON abc_consent_lab.bindings TO abc_salon_consent_projector;
GRANT SELECT (evidence_id,session_id,purpose,status,ack_at,valid_until)
 ON abc_consent_lab.evidence TO abc_salon_consent_projector;

GRANT SELECT (consent_id,session_id,tenant_id,branch_id,client_id,status,purpose,synthetic_salon_sample,
              valid_until,verified_at,revoked_at)
 ON abc.consent_evidence TO abc_salon_consent_projector;
GRANT INSERT (consent_id,tenant_id,branch_id,client_id,session_id,status,purpose,
              disclosure_version,evidence_digest,retention_policy_id,created_at,synthetic_salon_sample)
 ON abc.consent_evidence TO abc_salon_consent_projector;
GRANT UPDATE (status,verified_at,valid_until,revoked_at) ON abc.consent_evidence TO abc_salon_consent_projector;
GRANT INSERT ON abc.consent_status_audit TO abc_salon_consent_projector;

CREATE POLICY salon_projection_rows ON abc.consent_evidence TO abc_salon_consent_projector
 USING (synthetic_salon_sample) WITH CHECK (synthetic_salon_sample);
CREATE POLICY salon_projection_audit ON abc.consent_status_audit FOR INSERT TO abc_salon_consent_projector
 WITH CHECK (EXISTS (SELECT 1 FROM abc.consent_evidence c
  WHERE c.consent_id=consent_status_audit.consent_id AND c.synthetic_salon_sample));

CREATE FUNCTION abc.salon_sample_visible(sid uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT current_database()='abc_phase04_ci'
  AND current_setting('abc.synthetic_consent_preview',true)='1'
  AND current_setting('abc.issuer',true)='https://calendar.example.test/realm'
  AND EXISTS(SELECT 1 FROM abc_consent_lab.bindings b
       WHERE b.enabled AND b.canonical_candidate AND b.session_id=sid
       AND b.specialist=current_setting('abc.subject',true)
       AND b.tenant_id=current_setting('abc.tenant',true)
       AND b.branch_id=current_setting('abc.branch',true));
$$;
ALTER FUNCTION abc.salon_sample_visible(uuid) OWNER TO abc_salon_consent_projector;
REVOKE ALL ON FUNCTION abc.salon_sample_visible(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION abc.salon_sample_visible(uuid) TO abc_app;

-- The other security-definer engine roles cannot use these rows, even if they
-- acquire additional permissive SELECT policies in an unrelated migration.
CREATE POLICY salon_projection_engine_isolation ON abc.consent_evidence AS RESTRICTIVE FOR SELECT TO PUBLIC
 USING (NOT synthetic_salon_sample OR current_user IN ('abc_app','abc_salon_consent_projector'));
CREATE POLICY salon_projection_scope ON abc.consent_evidence AS RESTRICTIVE FOR SELECT TO abc_app
 USING (NOT synthetic_salon_sample OR abc.salon_sample_visible(session_id));

CREATE FUNCTION abc.guard_salon_sample_flag() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
BEGIN
  IF (TG_OP='INSERT' AND NEW.synthetic_salon_sample AND current_user<>'abc_salon_consent_projector')
     OR (TG_OP='UPDATE' AND NEW.synthetic_salon_sample IS DISTINCT FROM OLD.synthetic_salon_sample) THEN
    RAISE EXCEPTION 'synthetic provenance is guarded' USING ERRCODE='23514';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER guard_salon_sample_flag BEFORE INSERT OR UPDATE OF synthetic_salon_sample ON abc.consent_evidence
 FOR EACH ROW EXECUTE FUNCTION abc.guard_salon_sample_flag();

CREATE FUNCTION abc_consent_lab.freeze_projection_mode() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
BEGIN
  IF NEW.canonical_candidate IS DISTINCT FROM OLD.canonical_candidate
     AND EXISTS(SELECT 1 FROM abc_consent_lab.evidence e WHERE e.session_id=OLD.session_id) THEN
    RAISE EXCEPTION 'consent_lab_conflict';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER freeze_sample_enrollment BEFORE UPDATE OF canonical_candidate ON abc_consent_lab.bindings
 FOR EACH ROW EXECUTE FUNCTION abc_consent_lab.freeze_projection_mode();

CREATE FUNCTION abc_consent_lab.publish_sample() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE
  binding abc_consent_lab.bindings;
  receipt_at timestamptz:=clock_timestamp();
BEGIN
  SELECT * INTO STRICT binding FROM abc_consent_lab.bindings b WHERE b.session_id=NEW.session_id;
  IF NOT binding.canonical_candidate THEN RETURN NULL; END IF;
  IF current_database()<>'abc_phase04_ci' OR NOT binding.enabled
     OR current_setting('abc.lab_projection',true) IS DISTINCT FROM '1'
     OR current_setting('abc.lab_issuer',true) IS DISTINCT FROM 'https://calendar.example.test/realm'
     OR NOT pg_has_role(session_user,'abc_consent_lab_runtime','USAGE') THEN
    RAISE EXCEPTION 'consent_lab_denied';
  END IF;
  IF TG_OP='INSERT' THEN
    -- Only supersede expired receipts from this synthetic source; never retire
    -- historical or independently issued real evidence.
    UPDATE abc.consent_evidence c SET status='EXPIRED'
    FROM abc_consent_lab.evidence prior
    WHERE c.consent_id=prior.evidence_id AND c.synthetic_salon_sample AND c.session_id=NEW.session_id
      AND prior.purpose=NEW.purpose AND (
        (c.status='PENDING_VERIFICATION' AND prior.ack_at+interval '15 minutes'<=receipt_at)
        OR (c.status='ACTIVE' AND c.valid_until<=receipt_at)
      );
    INSERT INTO abc.consent_evidence (consent_id,tenant_id,branch_id,client_id,session_id,status,purpose,
         disclosure_version,evidence_digest,retention_policy_id,created_at,synthetic_salon_sample)
      VALUES(NEW.evidence_id,binding.tenant_id,binding.branch_id,binding.client_id,binding.session_id,
         'PENDING_VERIFICATION',ARRAY[NEW.purpose],NEW.disclosure,encode(NEW.digest,'hex'),
         'test-only-salon-consent-v1',NEW.ack_at,true);
  ELSIF NEW.status IS DISTINCT FROM OLD.status THEN
    IF NEW.status='ACTIVE' THEN
      UPDATE abc.consent_evidence SET status='ACTIVE',verified_at=receipt_at,valid_until=NEW.valid_until
        WHERE consent_id=NEW.evidence_id AND synthetic_salon_sample AND status='PENDING_VERIFICATION';
    ELSIF NEW.status IN ('WITHDRAWN','REJECTED') THEN
      UPDATE abc.consent_evidence SET status='WITHDRAWN',revoked_at=receipt_at
        WHERE consent_id=NEW.evidence_id AND synthetic_salon_sample AND status IN ('PENDING_VERIFICATION','ACTIVE');
    ELSE
      RAISE EXCEPTION 'consent_lab_invalid';
    END IF;
    IF NOT FOUND THEN RAISE EXCEPTION 'consent_lab_conflict'; END IF;
  END IF;
  RETURN NULL;
END $$;
ALTER FUNCTION abc_consent_lab.publish_sample() OWNER TO abc_salon_consent_projector;
REVOKE ALL ON FUNCTION abc_consent_lab.publish_sample() FROM PUBLIC;
CREATE TRIGGER publish_sample AFTER INSERT OR UPDATE OF status,valid_until ON abc_consent_lab.evidence
 FOR EACH ROW EXECUTE FUNCTION abc_consent_lab.publish_sample();
COMMIT;
