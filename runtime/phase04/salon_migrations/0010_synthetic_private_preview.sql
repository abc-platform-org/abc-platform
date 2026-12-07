-- Separate disposable preview custody. Neither the physical upload nor live
-- model path can access this schema, its locked source bytes or its receipts.
BEGIN;
CREATE SCHEMA abc_fixture_previews;
REVOKE ALL ON SCHEMA abc_fixture_previews FROM PUBLIC;
CREATE ROLE abc_fixture_preview_broker NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS;
CREATE ROLE abc_fixture_preview_runtime NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS;
GRANT USAGE ON SCHEMA abc_fixture_previews
 TO abc_fixture_preview_broker,abc_fixture_preview_runtime,abc_salon_consent_projector;
GRANT USAGE ON SCHEMA abc_fixture_originals TO abc_fixture_preview_broker;
GRANT SELECT ON abc_fixture_originals.originals TO abc_fixture_preview_broker;
GRANT EXECUTE ON FUNCTION abc_fixture_originals.lock_authority(uuid,integer) TO abc_fixture_preview_broker;

CREATE TABLE abc_fixture_previews.jobs (
 job_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 session_id uuid NOT NULL,
 source_asset_id uuid NOT NULL REFERENCES abc_fixture_originals.originals,
 variant text NOT NULL CHECK(variant IN ('WARM_TEST','COOL_TEST')),
 original_version integer NOT NULL,
 state_version integer NOT NULL,
 capture_proof uuid NOT NULL,
 processing_proof uuid NOT NULL,
 storage_proof uuid NOT NULL,
 request_id uuid NOT NULL,
 UNIQUE(session_id,request_id)
);
CREATE TABLE abc_fixture_previews.previews (
 preview_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 job_id uuid NOT NULL UNIQUE REFERENCES abc_fixture_previews.jobs,
 stored_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 pixel_digest bytea NOT NULL CHECK(octet_length(pixel_digest)=32),
 pixels bytea NOT NULL CHECK(octet_length(pixels)=196608),
 CHECK(pixel_digest=sha256(int4send(256)||int4send(256)||pixels))
);
GRANT SELECT,INSERT ON abc_fixture_previews.jobs,abc_fixture_previews.previews TO abc_fixture_preview_broker;

-- Immutable evidence catalog for this fixture profile. The render is checked
-- independently in Python; PostgreSQL also checks the exact normalized output
-- against this catalog before it is allowed into private custody.
CREATE TABLE abc_fixture_previews.calibration_outputs (
 source_fixture text NOT NULL,
 variant text NOT NULL,
 profile_version text NOT NULL DEFAULT 'calibration-oval-v1',
 editable_digest text NOT NULL DEFAULT 'd0229013eeb80063ef73e2111ada34f1054c0d205659529b4e8b344a987e71e8',
 protected_digest text NOT NULL DEFAULT '129850ea3314bd49576d1eef1f7f469e5d0839b5936367277b84f06166ef1b38',
 changed_inside integer NOT NULL CHECK(changed_inside>0),
 pixel_digest bytea NOT NULL CHECK(octet_length(pixel_digest)=32),
 PRIMARY KEY(source_fixture,variant)
);
INSERT INTO abc_fixture_previews.calibration_outputs(source_fixture,variant,changed_inside,pixel_digest) VALUES
 ('REFERENCE','WARM_TEST',16332,decode('3154ab3ff5707c8133806c8190263d60011839bee590abaf23bbcc92f0b7b863','hex')),
 ('REFERENCE','COOL_TEST',16332,decode('b1a90627acb31b42e18e305f969709ccf7585e90f4601466add74970831214b7','hex')),
 ('REFERENCE_ALT','WARM_TEST',16332,decode('1235bb606c2dca5f45878e64cce6729b1d2d7058d9e42ab0c5e659bbcc0535bd','hex')),
 ('REFERENCE_ALT','COOL_TEST',16332,decode('6de9eed1a26595686ab229637859b95a33291ffdc161067e74373e7a9276b2e2','hex'));
GRANT SELECT ON abc_fixture_previews.calibration_outputs TO abc_fixture_preview_broker;

CREATE FUNCTION abc_fixture_previews.lock_storage(
 p_session uuid,p_tenant text,p_branch text,p_client text
) RETURNS TABLE(proof uuid,valid_to timestamptz)
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT c.consent_id,c.valid_until
 FROM abc.consent_evidence c
 WHERE (c.session_id,c.tenant_id,c.branch_id,c.client_id)=(p_session,p_tenant,p_branch,p_client)
   AND c.synthetic_salon_sample AND c.purpose=ARRAY['PREVIEW_STORAGE']::text[]
   AND c.status='ACTIVE' AND c.revoked_at IS NULL AND c.verified_at IS NOT NULL
   AND c.valid_until>clock_timestamp() AND c.evidence_digest<>'' AND c.retention_policy_id<>''
 FOR SHARE OF c;
$$;
ALTER FUNCTION abc_fixture_previews.lock_storage(uuid,text,text,text) OWNER TO abc_salon_consent_projector;
REVOKE ALL ON FUNCTION abc_fixture_previews.lock_storage(uuid,text,text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION abc_fixture_previews.lock_storage(uuid,text,text,text) TO abc_fixture_preview_broker;

CREATE FUNCTION abc_fixture_previews.transact(
 p_operation text,p_session uuid,p_state_version integer,p_asset uuid,
 p_request uuid,p_job uuid,p_pixels bytea,p_variant text DEFAULT NULL
) RETURNS TABLE(receipt jsonb,internal_pixels bytea)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE
 permit record;
 storage_permit record;
 original abc_fixture_originals.originals;
 job abc_fixture_previews.jobs;
 derived abc_fixture_previews.previews;
 recipe abc_fixture_previews.calibration_outputs;
 evidence jsonb;
BEGIN
 IF current_database()<>'abc_phase04_ci'
    OR current_setting('abc.fixture_issuer',true) IS DISTINCT FROM 'https://calendar.example.test/realm'
    OR NOT pg_has_role(session_user,'abc_fixture_preview_runtime','USAGE') THEN
   RAISE EXCEPTION 'fixture_preview_denied';
 END IF;
 IF p_operation IS NULL OR p_operation NOT IN ('PREPARE','SOURCE','FINISH','VIEW','CHECK')
    OR p_session IS NULL OR p_state_version IS NULL OR p_state_version<0 THEN
   RAISE EXCEPTION 'fixture_preview_invalid';
 END IF;
 IF (p_variant IS NOT NULL AND p_variant NOT IN ('WARM_TEST','COOL_TEST'))
    OR (p_variant IS NOT NULL AND p_operation NOT IN ('PREPARE','VIEW')) THEN
   RAISE EXCEPTION 'fixture_studio_variant_unavailable';
 END IF;
 IF p_operation='PREPARE' THEN
   IF p_asset IS NULL OR p_request IS NULL OR p_job IS NOT NULL OR p_pixels IS NOT NULL THEN
     RAISE EXCEPTION 'fixture_preview_invalid';
   END IF;
 ELSIF p_asset IS NOT NULL OR p_request IS NOT NULL
   OR (p_operation IN ('SOURCE','FINISH','CHECK') AND p_job IS NULL)
   OR (p_operation='FINISH' AND octet_length(p_pixels) IS DISTINCT FROM 196608)
   OR (p_operation<>'FINISH' AND p_pixels IS NOT NULL) THEN
   RAISE EXCEPTION 'fixture_preview_invalid';
 END IF;

 -- Use the original's session lock, then lock its two canonical proofs and
 -- the independent storage proof. The CPU work runs outside this transaction.
 PERFORM pg_advisory_xact_lock(hashtextextended(p_session::text,710009));
 SELECT * INTO permit FROM abc_fixture_originals.lock_authority(p_session,p_state_version);
 IF NOT FOUND THEN RAISE EXCEPTION 'fixture_preview_denied'; END IF;
 SELECT * INTO storage_permit FROM abc_fixture_previews.lock_storage(
   p_session,permit.scope_tenant,permit.scope_branch,permit.scope_client);
 IF NOT FOUND THEN RAISE EXCEPTION 'fixture_preview_storage_required'; END IF;
 SELECT * INTO original FROM abc_fixture_originals.originals o
   WHERE o.session_id=p_session ORDER BY o.original_version DESC LIMIT 1;
 IF NOT FOUND OR (original.tenant_id,original.branch_id,original.client_id,original.state_version,
     original.capture_consent_id,original.processing_consent_id) IS DISTINCT FROM
     (permit.scope_tenant,permit.scope_branch,permit.scope_client,p_state_version,
      permit.capture_proof,permit.processing_proof) THEN RAISE EXCEPTION 'fixture_preview_denied'; END IF;

 IF p_operation='PREPARE' THEN
   IF p_asset IS DISTINCT FROM original.asset_id THEN RAISE EXCEPTION 'fixture_preview_stale'; END IF;
   SELECT * INTO job FROM abc_fixture_previews.jobs j WHERE j.session_id=p_session AND j.request_id=p_request;
   IF NOT FOUND THEN
     INSERT INTO abc_fixture_previews.jobs(session_id,source_asset_id,original_version,state_version,variant,
          capture_proof,processing_proof,storage_proof,request_id)
       VALUES(p_session,original.asset_id,original.original_version,p_state_version,coalesce(p_variant,'WARM_TEST'),
          permit.capture_proof,permit.processing_proof,storage_permit.proof,p_request)
       RETURNING * INTO job;
   ELSIF job.variant IS DISTINCT FROM coalesce(p_variant,'WARM_TEST') THEN
     RAISE EXCEPTION 'fixture_preview_stale';
   END IF;
 ELSIF p_job IS NOT NULL THEN
   SELECT * INTO job FROM abc_fixture_previews.jobs j WHERE j.session_id=p_session AND j.job_id=p_job;
 ELSE
   SELECT j.* INTO job FROM abc_fixture_previews.jobs j
   JOIN abc_fixture_previews.previews v ON v.job_id=j.job_id
   WHERE j.session_id=p_session AND j.source_asset_id=original.asset_id
    AND (p_variant IS NULL OR j.variant=p_variant)
    AND j.capture_proof=permit.capture_proof AND j.processing_proof=permit.processing_proof
    AND j.storage_proof=storage_permit.proof ORDER BY v.stored_at DESC,v.preview_id DESC LIMIT 1;
 END IF;
 IF job.job_id IS NULL THEN RAISE EXCEPTION 'fixture_preview_missing'; END IF;
 IF p_operation='VIEW' AND p_variant IS NOT NULL AND job.variant<>p_variant THEN
   RAISE EXCEPTION 'fixture_preview_stale';
 END IF;
 IF (job.source_asset_id,job.original_version,job.state_version,job.capture_proof,job.processing_proof,job.storage_proof)
   IS DISTINCT FROM (original.asset_id,original.original_version,p_state_version,
                     permit.capture_proof,permit.processing_proof,storage_permit.proof) THEN
   RAISE EXCEPTION 'fixture_preview_stale';
 END IF;

 SELECT * INTO recipe FROM abc_fixture_previews.calibration_outputs c
    WHERE c.source_fixture=original.fixture AND c.variant=job.variant;
 IF NOT FOUND THEN RAISE EXCEPTION 'fixture_studio_variant_unavailable'; END IF;
 SELECT * INTO derived FROM abc_fixture_previews.previews v WHERE v.job_id=job.job_id;
 IF p_operation='FINISH' THEN
   IF sha256(int4send(256)||int4send(256)||p_pixels)<>recipe.pixel_digest THEN
     RAISE EXCEPTION 'fixture_preview_invalid';
   END IF;
   IF derived.preview_id IS NULL THEN
     INSERT INTO abc_fixture_previews.previews(job_id,pixel_digest,pixels)
      VALUES(job.job_id,recipe.pixel_digest,p_pixels) RETURNING * INTO derived;
   END IF;
 ELSIF p_operation IN ('VIEW','CHECK') AND derived.preview_id IS NULL THEN
   RAISE EXCEPTION 'fixture_preview_missing';
 END IF;
 IF derived.preview_id IS NOT NULL THEN
   IF derived.pixel_digest<>recipe.pixel_digest THEN RAISE EXCEPTION 'fixture_preview_invalid'; END IF;
   -- Counters are for this exact, verified synthetic pixel recipe only.
   evidence:=jsonb_build_object('profile',recipe.profile_version,'editable_mask_digest',recipe.editable_digest,
       'protected_mask_digest',recipe.protected_digest,'changed_inside',recipe.changed_inside,
       'changed_locked',0,'changed_protected',0,'qa_status','REQUIRES_REVIEW');
 END IF;
 IF least(permit.valid_to,storage_permit.valid_to)<=clock_timestamp() THEN
   RAISE EXCEPTION 'fixture_preview_denied';
 END IF;

 RETURN QUERY SELECT jsonb_strip_nulls(jsonb_build_object(
   'job_id',job.job_id,'session_id',job.session_id,'source_asset_id',original.asset_id,
   'source_version',original.original_version,'state_version',p_state_version,
   'source_digest',encode(original.pixel_digest,'hex'),'preview_id',derived.preview_id,
   'preview_digest',encode(derived.pixel_digest,'hex'),'variant',job.variant,'visual_evidence',evidence,
   'status',CASE WHEN derived.preview_id IS NULL THEN 'PREPARED' ELSE 'REVIEW_ONLY' END,
   'synthetic_only',true,'execution_authorized',false,'customer_media_accepted',false)),
   CASE p_operation WHEN 'SOURCE' THEN original.pixels WHEN 'VIEW' THEN derived.pixels ELSE NULL::bytea END;
END $$;
ALTER FUNCTION abc_fixture_previews.transact(text,uuid,integer,uuid,uuid,uuid,bytea,text) OWNER TO abc_fixture_preview_broker;
REVOKE ALL ON FUNCTION abc_fixture_previews.transact(text,uuid,integer,uuid,uuid,uuid,bytea,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION abc_fixture_previews.transact(text,uuid,integer,uuid,uuid,uuid,bytea,text) TO abc_fixture_preview_runtime;
COMMIT;
