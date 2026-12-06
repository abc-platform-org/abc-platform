-- Local candidate for frozen createClient: registration, admission and receipt are atomic.
ALTER TABLE abc_calendar.client_directory
 ADD COLUMN created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 ADD COLUMN preferred_language text CHECK(preferred_language IN ('fa','en','other')),
 ADD COLUMN record_version integer NOT NULL DEFAULT 0 CHECK(record_version>=0);

CREATE ROLE abc_calendar_registrar NOLOGIN NOINHERIT NOSUPERUSER NOCREATEROLE NOBYPASSRLS;
GRANT USAGE ON SCHEMA abc,abc_calendar TO abc_calendar_registrar;
GRANT EXECUTE ON FUNCTION abc_calendar.lock_branch(text,text) TO abc_calendar_registrar;
GRANT SELECT ON abc.memberships TO abc_calendar_registrar;
CREATE POLICY calendar_registrar_membership ON abc.memberships FOR SELECT TO abc_calendar_registrar
 USING (active AND issuer=current_setting('abc.issuer',true)
   AND subject=current_setting('abc.subject',true) AND role IN ('RECEPTION','SALON_MANAGER','SPECIALIST'));

GRANT SELECT (tenant_id,branch_id) ON abc_calendar.branch_config TO abc_calendar_registrar;
CREATE POLICY calendar_registrar_branch ON abc_calendar.branch_config FOR SELECT TO abc_calendar_registrar
 USING(EXISTS(SELECT 1 FROM abc.memberships m WHERE m.tenant_id=branch_config.tenant_id
   AND m.branch_id=branch_config.branch_id AND m.role IN ('RECEPTION','SALON_MANAGER')));

CREATE POLICY calendar_registrar_admission_read ON abc_calendar.admitted_clients FOR SELECT TO abc_calendar_registrar
 USING(active AND EXISTS(SELECT 1 FROM abc.memberships m WHERE m.tenant_id=admitted_clients.tenant_id
   AND m.branch_id=admitted_clients.branch_id AND m.role IN ('RECEPTION','SALON_MANAGER')));
CREATE POLICY calendar_registrar_admit ON abc_calendar.admitted_clients FOR INSERT TO abc_calendar_registrar
 WITH CHECK(active AND EXISTS(SELECT 1 FROM abc.memberships m WHERE m.tenant_id=admitted_clients.tenant_id
   AND m.branch_id=admitted_clients.branch_id AND m.role IN ('RECEPTION','SALON_MANAGER')));

CREATE POLICY calendar_registrar_directory_read ON abc_calendar.client_directory FOR SELECT TO abc_calendar_registrar
 USING(EXISTS(SELECT 1 FROM abc.memberships m WHERE m.tenant_id=client_directory.tenant_id
   AND m.branch_id=client_directory.branch_id AND m.role IN ('RECEPTION','SALON_MANAGER')));
CREATE POLICY calendar_registrar_directory_insert ON abc_calendar.client_directory FOR INSERT TO abc_calendar_registrar
 WITH CHECK(record_version=0 AND EXISTS(SELECT 1 FROM abc.memberships m WHERE m.tenant_id=client_directory.tenant_id
   AND m.branch_id=client_directory.branch_id AND m.role IN ('RECEPTION','SALON_MANAGER')));
GRANT INSERT,SELECT ON abc_calendar.admitted_clients,abc_calendar.client_directory TO abc_calendar_registrar;

CREATE TABLE abc_calendar.registration_receipts (
  tenant_id text NOT NULL, branch_id text NOT NULL, issuer text NOT NULL, subject text NOT NULL,
  request_key text NOT NULL CHECK(request_key ~ '^[A-Za-z0-9_.:-]{1,128}$'),
  fingerprint bytea NOT NULL CHECK(octet_length(fingerprint)=32),
  client_id text NOT NULL,
  PRIMARY KEY(tenant_id,branch_id,issuer,subject,request_key),
  FOREIGN KEY(tenant_id,branch_id,client_id) REFERENCES abc_calendar.client_directory
);
ALTER TABLE abc_calendar.registration_receipts ENABLE ROW LEVEL SECURITY;
ALTER TABLE abc_calendar.registration_receipts FORCE ROW LEVEL SECURITY;
CREATE POLICY calendar_registrar_own_receipt ON abc_calendar.registration_receipts
 TO abc_calendar_registrar USING (issuer=current_setting('abc.issuer',true)
     AND subject=current_setting('abc.subject',true))
 WITH CHECK(issuer=current_setting('abc.issuer',true) AND subject=current_setting('abc.subject',true)
   AND EXISTS(SELECT 1 FROM abc.memberships m WHERE m.tenant_id=registration_receipts.tenant_id
     AND m.branch_id=registration_receipts.branch_id AND m.role IN ('RECEPTION','SALON_MANAGER')));
GRANT SELECT,INSERT ON abc_calendar.registration_receipts TO abc_calendar_registrar;

CREATE FUNCTION abc_calendar.register_client(b text, display text, lang text, req text)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog
AS $$
DECLARE
    iss text:=current_setting('abc.issuer',true);
    sub text:=current_setting('abc.subject',true);
    tenants text[];
    tenant text;
    hash bytea;
    prior abc_calendar.registration_receipts;
    profile abc_calendar.client_directory;
    minted text;
BEGIN
    IF b IS NULL OR length(b) NOT BETWEEN 1 AND 128 OR display IS NULL
       OR length(display) NOT BETWEEN 1 AND 120 OR display<>btrim(display)
       OR display ~ '[[:cntrl:]]' OR (lang IS NOT NULL AND lang NOT IN ('fa','en','other'))
       OR req IS NULL OR req !~ '^[A-Za-z0-9_.:-]{1,128}$' THEN
      RAISE EXCEPTION 'client_registration_invalid';
    END IF;
    IF iss IS NULL OR iss='' OR sub IS NULL OR sub='' THEN
      RAISE EXCEPTION 'client_registration_denied';
    END IF;
    -- Key lock precedes authority check, so a waiting request sees a later revocation.
    PERFORM pg_advisory_xact_lock(hashtextextended(jsonb_build_array(iss,sub,b,req)::text,710005));
    SELECT array_agg(DISTINCT m.tenant_id) INTO tenants FROM abc.memberships m WHERE m.branch_id=b;
    IF coalesce(cardinality(tenants),0)<>1 THEN RAISE EXCEPTION 'client_registration_denied'; END IF;
    tenant:=tenants[1];
    IF NOT EXISTS(SELECT 1 FROM abc_calendar.branch_config c WHERE c.tenant_id=tenant AND c.branch_id=b) THEN
      RAISE EXCEPTION 'client_registration_denied';
    END IF;
    hash:=sha256(convert_to(jsonb_build_array(display,lang)::text,'UTF8'));
    SELECT * INTO prior FROM abc_calendar.registration_receipts r
      WHERE r.tenant_id=tenant AND r.branch_id=b AND r.issuer=iss AND r.subject=sub AND r.request_key=req;
    IF FOUND THEN
      IF prior.fingerprint<>hash THEN RAISE EXCEPTION 'client_registration_conflict'; END IF;
      SELECT d.* INTO profile FROM abc_calendar.client_directory d
        JOIN abc_calendar.admitted_clients a USING(tenant_id,branch_id,client_id)
        WHERE d.tenant_id=tenant AND d.branch_id=b AND d.client_id=prior.client_id AND a.active;
      IF NOT FOUND THEN RAISE EXCEPTION 'client_registration_denied'; END IF;
    ELSE
      minted:=gen_random_uuid()::text;
      INSERT INTO abc_calendar.admitted_clients(tenant_id,branch_id,client_id,active) VALUES(tenant,b,minted,true);
      INSERT INTO abc_calendar.client_directory(tenant_id,branch_id,client_id,display_name,preferred_language)
        VALUES(tenant,b,minted,display,lang) RETURNING * INTO profile;
      INSERT INTO abc_calendar.registration_receipts(tenant_id,branch_id,issuer,subject,request_key,fingerprint,client_id)
        VALUES(tenant,b,iss,sub,req,hash,minted);
    END IF;
    RETURN jsonb_strip_nulls(jsonb_build_object('client_id',profile.client_id,'tenant_id',profile.tenant_id,
      'branch_id',profile.branch_id,'display_name',profile.display_name,'record_version',profile.record_version,
      'created_at',to_char(profile.created_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
      'preferred_language',profile.preferred_language));
END $$;
ALTER FUNCTION abc_calendar.register_client(text,text,text,text) OWNER TO abc_calendar_registrar;
REVOKE ALL ON FUNCTION abc_calendar.register_client(text,text,text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION abc_calendar.register_client(text,text,text,text) TO abc_calendar_runtime;
