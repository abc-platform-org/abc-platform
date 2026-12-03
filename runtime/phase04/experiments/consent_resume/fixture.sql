-- Isolated acceptance candidate; never add to the deployment migration list.
BEGIN;
DO $fixture$
BEGIN
  IF current_database() <> 'abc_phase04_resume_ci'
     OR NOT coalesce(inet_server_addr() = inet '127.0.0.1', false) THEN
    RAISE EXCEPTION 'disposable loopback resume database required';
  END IF;
END
$fixture$;

CREATE TABLE abc.resume_fixture_receipt (
  session_id uuid NOT NULL REFERENCES abc.sessions(session_id),
  request_key text NOT NULL,
  expected_version integer NOT NULL,
  result_version integer NOT NULL CHECK(result_version=expected_version+1),
  consent_id uuid NOT NULL REFERENCES abc.consent_evidence(consent_id),
  issuer text NOT NULL,
  actor text NOT NULL,
  response jsonb NOT NULL,
  PRIMARY KEY(session_id, request_key),
  UNIQUE(session_id, result_version)
);
ALTER TABLE abc.resume_fixture_receipt ENABLE ROW LEVEL SECURITY;
ALTER TABLE abc.resume_fixture_receipt FORCE ROW LEVEL SECURITY;
REVOKE ALL ON abc.resume_fixture_receipt FROM PUBLIC, abc_app;

-- Takes locked consent and membership witnesses for the exact fixture scope.
-- AI_PROCESSING is an explicit fixture requirement, not a real consent policy.
CREATE FUNCTION abc.resume_fixture_authority(s abc.sessions) RETURNS uuid
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,abc AS $authority$
DECLARE
  grant_id uuid;
BEGIN
  IF current_database() <> 'abc_phase04_resume_ci'
     OR session_user <> 'abc_app'
     OR s.session_id IS NULL
     OR s.service_id IS DISTINCT FROM 'synthetic:hair-color'
     OR s.tenant_id NOT LIKE 'resume-fixture-%'
     OR s.client_id IS NULL OR s.client_id NOT LIKE 'resume-client-%'
     OR s.tenant_id IS DISTINCT FROM current_setting('abc.tenant',true)
     OR s.branch_id IS DISTINCT FROM current_setting('abc.branch',true)
     OR s.specialist_id IS DISTINCT FROM current_setting('abc.subject',true)
     OR current_setting('abc.issuer',true) IS DISTINCT FROM 'https://phase04-resume.example.test'
     OR NOT abc.eng14_workload_allowed(s.tenant_id)
     OR NOT EXISTS (
       SELECT 1 FROM abc.memberships m
       WHERE m.issuer=current_setting('abc.issuer',true)
         AND m.subject=s.specialist_id AND m.tenant_id=s.tenant_id
         AND m.branch_id=s.branch_id AND m.role='SPECIALIST'
         AND m.active AND m.verified_qualification FOR SHARE OF m
     ) THEN
    RAISE EXCEPTION 'resume fixture authority denied' USING ERRCODE='42501';
  END IF;

  SELECT c.consent_id INTO grant_id FROM abc.consent_evidence c
  WHERE c.session_id=s.session_id AND c.tenant_id=s.tenant_id
    AND c.branch_id=s.branch_id AND c.client_id=s.client_id
    AND c.status='ACTIVE' AND c.revoked_at IS NULL
    AND c.verified_at <= clock_timestamp() AND c.valid_until > clock_timestamp()
    AND c.purpose @> ARRAY['AI_PROCESSING']::text[]
  FOR SHARE OF c;
  IF grant_id IS NULL THEN
    RAISE EXCEPTION 'resume fixture consent denied' USING ERRCODE='42501';
  END IF;
  RETURN grant_id;
END
$authority$;
REVOKE ALL ON FUNCTION abc.resume_fixture_authority(abc.sessions) FROM PUBLIC;

CREATE FUNCTION abc.resume_fixture_transition_gate() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,abc AS $transition$
BEGIN
  IF NEW.checkpoint IS NOT NULL OR OLD.checkpoint IS DISTINCT FROM 'CREATED'
     OR NEW.state_version<>OLD.state_version+1
     OR (NEW.session_id,NEW.tenant_id,NEW.branch_id,NEW.specialist_id,NEW.client_id,
         NEW.service_id,NEW.appointment_id,NEW.last_event_id,NEW.created_at)
        IS DISTINCT FROM
        (OLD.session_id,OLD.tenant_id,OLD.branch_id,OLD.specialist_id,OLD.client_id,
         OLD.service_id,OLD.appointment_id,OLD.last_event_id,OLD.created_at)
  THEN
    RAISE EXCEPTION 'resume fixture transition denied' USING ERRCODE='42501';
  END IF;
  PERFORM abc.resume_fixture_authority(OLD);
  RETURN NEW;
END
$transition$;
REVOKE ALL ON FUNCTION abc.resume_fixture_transition_gate() FROM PUBLIC;

-- The baseline trigger remains the authority on every other transition.
DROP TRIGGER eng14_state_transition_gate_before_update ON abc.sessions;
CREATE TRIGGER eng14_state_transition_gate_before_update
  BEFORE UPDATE OF state ON abc.sessions FOR EACH ROW
  WHEN (NOT (OLD.state='PAUSED' AND NEW.state='CREATED'))
  EXECUTE FUNCTION abc.eng14_state_transition_gate();
CREATE TRIGGER resume_fixture_transition_before_update
  BEFORE UPDATE OF state ON abc.sessions FOR EACH ROW
  WHEN (OLD.state='PAUSED' AND NEW.state='CREATED')
  EXECUTE FUNCTION abc.resume_fixture_transition_gate();

CREATE FUNCTION abc.resume_fixture(
  target uuid, expected integer, intent text
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,abc AS $resume$
DECLARE
  s abc.sessions%ROWTYPE;
  prior abc.resume_fixture_receipt%ROWTYPE;
  grant_id uuid;
  result jsonb;
BEGIN
  IF expected IS NULL OR expected<0 OR expected>=2147483647 OR intent IS NULL
     OR length(intent) NOT BETWEEN 8 AND 128 OR intent !~ '^[A-Za-z0-9_.-]+$' THEN
    RAISE EXCEPTION 'invalid resume input' USING ERRCODE='22023';
  END IF;

  SELECT * INTO s FROM abc.sessions
  WHERE session_id=target AND tenant_id=current_setting('abc.tenant',true)
    AND branch_id=current_setting('abc.branch',true)
    AND specialist_id=current_setting('abc.subject',true)
  FOR UPDATE;
  IF NOT FOUND THEN RETURN NULL; END IF;
  grant_id := abc.resume_fixture_authority(s);

  SELECT * INTO prior FROM abc.resume_fixture_receipt
  WHERE session_id=target AND request_key=intent;
  IF FOUND THEN
    IF prior.expected_version<>expected OR prior.result_version<>s.state_version
       OR prior.consent_id<>grant_id OR s.state<>'CREATED'
       OR prior.issuer IS DISTINCT FROM current_setting('abc.issuer',true)
       OR prior.actor<>s.specialist_id THEN
      RAISE EXCEPTION 'stale resume receipt' USING ERRCODE='P0001';
    END IF;
    RETURN prior.response;
  END IF;

  IF s.state<>'PAUSED' OR s.checkpoint IS DISTINCT FROM 'CREATED' OR s.state_version<>expected THEN
    RAISE EXCEPTION 'stale resume checkpoint' USING ERRCODE='P0001';
  END IF;
  UPDATE abc.sessions SET state='CREATED', checkpoint=NULL,
      state_version=expected+1, updated_at=clock_timestamp()
  WHERE session_id=target AND state_version=expected AND state='PAUSED';
  IF NOT FOUND THEN
    RAISE EXCEPTION 'resume fixture CAS failed' USING ERRCODE='P0001';
  END IF;

  result:=jsonb_build_object('session_id',target,'state','CREATED',
      'state_version',expected+1,'mode','SYNTHETIC_RESUME_ONLY',
      'downstream_dispatch_authorized',false);
  INSERT INTO abc.resume_fixture_receipt VALUES(
    target,intent,expected,expected+1,grant_id,current_setting('abc.issuer',true),
    s.specialist_id,result);
  RETURN result;
END
$resume$;
REVOKE ALL ON FUNCTION abc.resume_fixture(uuid,integer,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION abc.resume_fixture(uuid,integer,text) TO abc_app;
COMMIT;
