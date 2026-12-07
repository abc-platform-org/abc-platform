-- Disposable only. No real media schema, serving route, or production storage.
BEGIN;
CREATE SCHEMA abc_fixture_originals;
REVOKE ALL ON SCHEMA abc_fixture_originals FROM PUBLIC;
CREATE ROLE abc_fixture_original_broker NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS;
CREATE ROLE abc_fixture_original_runtime NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS;
GRANT USAGE ON SCHEMA abc_fixture_originals
 TO abc_fixture_original_broker,abc_fixture_original_runtime,abc_salon_consent_projector;

-- The stored bytes are exactly the approved grayscale calibration cards, expanded to RGB.
-- Prefixing dimensions binds a pixel digest to its decoded geometry (same as visual QA).
CREATE TABLE abc_fixture_originals.originals (
 asset_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 session_id uuid NOT NULL,
 state_version int NOT NULL CHECK(state_version>=0),
 tenant_id text NOT NULL,
 branch_id text NOT NULL,
 client_id text NOT NULL,
 capture_consent_id uuid NOT NULL,
 processing_consent_id uuid NOT NULL,
 original_version int NOT NULL CHECK(original_version>0),
 supersedes_asset_id uuid REFERENCES abc_fixture_originals.originals,
 request_id uuid NOT NULL,
 fixture text NOT NULL CHECK(fixture IN ('REFERENCE','REFERENCE_ALT')),
 pixel_digest bytea NOT NULL CHECK(octet_length(pixel_digest)=32),
 pixels bytea NOT NULL CHECK(octet_length(pixels)=196608),
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 UNIQUE(session_id,original_version),
 UNIQUE(session_id,request_id),
 CHECK(capture_consent_id<>processing_consent_id),
 CHECK(pixel_digest=sha256(int4send(256)||int4send(256)||pixels))
);
GRANT SELECT,INSERT ON abc_fixture_originals.originals TO abc_fixture_original_broker;

-- Reuse the isolated consent projector's existing row lock privilege instead
-- of granting the custody role direct writes or visibility on consent rows.
GRANT SELECT (session_id,tenant_id,branch_id,client_id,specialist_id,state,state_version,appointment_id)
 ON abc.sessions TO abc_salon_consent_projector;
GRANT SELECT (evidence_digest,retention_policy_id) ON abc.consent_evidence TO abc_salon_consent_projector;
GRANT SELECT (issuer,subject,tenant_id,branch_id,role,active,verified_qualification)
 ON abc.memberships TO abc_salon_consent_projector;
CREATE POLICY original_lab_bound_session ON abc.sessions FOR SELECT TO abc_salon_consent_projector
 USING (appointment_id IS NOT NULL AND specialist_id=current_setting('abc.fixture_subject',true)
   AND EXISTS (SELECT 1 FROM abc_consent_lab.bindings b WHERE b.session_id=sessions.session_id
       AND b.enabled AND b.canonical_candidate AND
       (b.tenant_id,b.branch_id,b.client_id,b.specialist)=
       (sessions.tenant_id,sessions.branch_id,sessions.client_id,sessions.specialist_id)));
CREATE POLICY original_lab_membership ON abc.memberships FOR SELECT TO abc_salon_consent_projector
 USING (issuer=current_setting('abc.fixture_issuer',true)
   AND subject=current_setting('abc.fixture_subject',true)
   AND role='SPECIALIST' AND active AND verified_qualification);

CREATE FUNCTION abc_fixture_originals.lock_authority(p_session uuid,p_state_version integer)
RETURNS TABLE(scope_tenant text,scope_branch text,scope_client text,capture_proof uuid,processing_proof uuid,valid_to timestamptz)
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 WITH locked AS MATERIALIZED (
  SELECT s.tenant_id,s.branch_id,s.client_id,c.consent_id,c.purpose[1] AS purpose_key,c.valid_until
  FROM abc.sessions s
  JOIN abc.memberships m
    ON (m.tenant_id,m.branch_id,m.subject)=(s.tenant_id,s.branch_id,s.specialist_id)
   AND m.issuer=current_setting('abc.fixture_issuer',true) AND m.role='SPECIALIST'
   AND m.active AND m.verified_qualification
  JOIN abc.consent_evidence c
    ON (c.session_id,c.tenant_id,c.branch_id,c.client_id)=(s.session_id,s.tenant_id,s.branch_id,s.client_id)
  WHERE s.session_id=p_session AND s.state='CREATED' AND s.state_version=p_state_version
    AND s.specialist_id=current_setting('abc.fixture_subject',true)
    AND c.synthetic_salon_sample AND c.status='ACTIVE' AND c.verified_at IS NOT NULL
    AND c.revoked_at IS NULL AND c.valid_until>clock_timestamp()
    AND c.evidence_digest<>'' AND c.retention_policy_id<>''
    AND c.purpose IN (ARRAY['CAPTURE']::text[],ARRAY['AI_PROCESSING']::text[])
  ORDER BY c.purpose[1]
  FOR SHARE OF c
 )
 SELECT tenant_id,branch_id,client_id,
   (array_agg(DISTINCT consent_id) FILTER(WHERE purpose_key='CAPTURE'))[1],
   (array_agg(DISTINCT consent_id) FILTER(WHERE purpose_key='AI_PROCESSING'))[1],
   min(valid_until)
 FROM locked
 GROUP BY tenant_id,branch_id,client_id
 HAVING count(DISTINCT purpose_key)=2 AND min(valid_until)>clock_timestamp();
$$;
ALTER FUNCTION abc_fixture_originals.lock_authority(uuid,integer) OWNER TO abc_salon_consent_projector;
REVOKE ALL ON FUNCTION abc_fixture_originals.lock_authority(uuid,integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION abc_fixture_originals.lock_authority(uuid,integer) TO abc_fixture_original_broker;

CREATE FUNCTION abc_fixture_originals.transact(
 p_intent text,p_session uuid,p_state_version int,p_request uuid,
 p_asset uuid,p_fixture text,p_pixels bytea
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE
 authority record;
 selected abc_fixture_originals.originals;
 latest abc_fixture_originals.originals;
 expected_digest bytea;
 predecessor uuid;
BEGIN
 IF current_database()<>'abc_phase04_ci'
    OR current_setting('abc.fixture_issuer',true) IS DISTINCT FROM 'https://calendar.example.test/realm'
    OR NOT pg_has_role(session_user,'abc_fixture_original_runtime','USAGE') THEN
   RAISE EXCEPTION 'fixture_original_denied';
 END IF;
 IF p_intent IS NULL OR p_intent NOT IN ('REGISTER','READ','CHECK')
    OR p_session IS NULL OR p_state_version IS NULL OR p_state_version<0 THEN
   RAISE EXCEPTION 'fixture_original_invalid';
 END IF;
 IF p_intent='REGISTER' THEN
   IF p_request IS NULL OR p_asset IS NOT NULL OR octet_length(p_pixels) IS DISTINCT FROM 196608 THEN
     RAISE EXCEPTION 'fixture_original_invalid';
   END IF;
   -- Match byte content, not a caller's claim or the fixture label alone.
   expected_digest:=CASE p_fixture
    WHEN 'REFERENCE' THEN decode('93650d097a1db48581a566d435f94a510e9e4f5f755dae2c2c3fc08854087ca0','hex')
    WHEN 'REFERENCE_ALT' THEN decode('89634904b078648b6c1069608b6e9498755ab6197957d54ebb1df6907161a3d6','hex')
    ELSE NULL END;
   IF expected_digest IS NULL OR sha256(int4send(256)||int4send(256)||p_pixels)<>expected_digest THEN
     RAISE EXCEPTION 'fixture_original_invalid';
   END IF;
 ELSIF p_request IS NOT NULL OR p_fixture IS NOT NULL OR p_pixels IS NOT NULL
       OR (p_intent='CHECK' AND p_asset IS NULL) THEN
   RAISE EXCEPTION 'fixture_original_invalid';
 END IF;

 -- One version allocator per session. Get authority after waiting for the lock
 -- and retain both SHARE locks until the receipt transaction commits.
 PERFORM pg_advisory_xact_lock(hashtextextended(p_session::text,710009));
 SELECT * INTO authority FROM abc_fixture_originals.lock_authority(p_session,p_state_version);
 IF NOT FOUND OR authority.valid_to<=clock_timestamp() THEN RAISE EXCEPTION 'fixture_original_denied'; END IF;
 SELECT * INTO latest FROM abc_fixture_originals.originals o
   WHERE o.session_id=p_session ORDER BY o.original_version DESC LIMIT 1;

 IF p_intent='REGISTER' THEN
   SELECT * INTO selected FROM abc_fixture_originals.originals o
    WHERE o.session_id=p_session AND o.request_id=p_request;
   IF FOUND THEN
     IF selected.fixture IS DISTINCT FROM p_fixture OR selected.pixel_digest<>expected_digest THEN
       RAISE EXCEPTION 'fixture_original_conflict';
     END IF;
   ELSE
     INSERT INTO abc_fixture_originals.originals(
       session_id,state_version,tenant_id,branch_id,client_id,capture_consent_id,processing_consent_id,
       original_version,supersedes_asset_id,request_id,fixture,pixel_digest,pixels)
      VALUES(p_session,p_state_version,authority.scope_tenant,authority.scope_branch,authority.scope_client,
       authority.capture_proof,authority.processing_proof,coalesce(latest.original_version,0)+1,
       latest.asset_id,p_request,p_fixture,expected_digest,p_pixels) RETURNING * INTO selected;
     latest:=selected;
   END IF;
 ELSIF p_asset IS NULL THEN
   selected:=latest;
 ELSE
   SELECT * INTO selected FROM abc_fixture_originals.originals o
    WHERE o.session_id=p_session AND o.asset_id=p_asset;
 END IF;

 IF selected.asset_id IS NULL THEN RAISE EXCEPTION 'fixture_original_missing'; END IF;
 IF (selected.tenant_id,selected.branch_id,selected.client_id,selected.state_version,
      selected.capture_consent_id,selected.processing_consent_id) IS DISTINCT FROM
     (authority.scope_tenant,authority.scope_branch,authority.scope_client,p_state_version,
      authority.capture_proof,authority.processing_proof)
    OR authority.valid_to<=clock_timestamp()
    OR selected.pixel_digest<>sha256(int4send(256)||int4send(256)||selected.pixels)
    OR (p_intent='CHECK' AND selected.asset_id IS DISTINCT FROM latest.asset_id) THEN
   RAISE EXCEPTION 'fixture_original_denied';
 END IF;
 SELECT o.asset_id INTO predecessor FROM abc_fixture_originals.originals o
   WHERE o.asset_id=selected.supersedes_asset_id AND o.session_id=p_session
    AND (o.capture_consent_id,o.processing_consent_id,o.state_version)=
        (authority.capture_proof,authority.processing_proof,p_state_version);

 RETURN jsonb_strip_nulls(jsonb_build_object(
   'asset_id',selected.asset_id,'session_id',p_session,'state_version',p_state_version,
   'original_version',selected.original_version,'supersedes_asset_id',predecessor,
   'fixture',selected.fixture,'pixel_digest',encode(selected.pixel_digest,'hex'),
   'is_current',selected.asset_id=latest.asset_id,'synthetic_only',true,
   'handoff_authorized',false,'customer_media_accepted',false));
END $$;
ALTER FUNCTION abc_fixture_originals.transact(text,uuid,int,uuid,uuid,text,bytea) OWNER TO abc_fixture_original_broker;
REVOKE ALL ON FUNCTION abc_fixture_originals.transact(text,uuid,int,uuid,uuid,text,bytea) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION abc_fixture_originals.transact(text,uuid,int,uuid,uuid,text,bytea) TO abc_fixture_original_runtime;
COMMIT;
