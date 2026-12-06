-- Phase 10 product appointment core. Explicit opt-in; never run migrations from HTTP.
BEGIN;
CREATE SCHEMA IF NOT EXISTS abc_calendar;
REVOKE ALL ON SCHEMA abc_calendar FROM PUBLIC;
CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA abc_calendar;
SET LOCAL search_path = pg_catalog,abc_calendar,public;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='abc_calendar_runtime') THEN
    CREATE ROLE abc_calendar_runtime NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='abc_calendar_writer') THEN
    CREATE ROLE abc_calendar_writer NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('abc_calendar_runtime','abc_calendar_writer')
              AND (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolcanlogin))
     OR pg_has_role('abc_calendar_runtime','abc_calendar_writer','MEMBER') THEN
    RAISE EXCEPTION 'unsafe_calendar_database_roles';
  END IF;
END $$;
GRANT USAGE ON SCHEMA abc,abc_calendar TO abc_calendar_runtime,abc_calendar_writer;
GRANT SELECT ON abc.memberships TO abc_calendar_runtime,abc_calendar_writer;
CREATE POLICY abc_calendar_membership_self ON abc.memberships FOR SELECT
  TO abc_calendar_runtime,abc_calendar_writer
  USING (issuer=current_setting('abc.issuer',true) AND subject=current_setting('abc.subject',true) AND active);

-- Trusted catalog/admission projections, populated by authorized back-office operators only.
CREATE TABLE abc_calendar.branch_config (
  tenant_id text NOT NULL, branch_id text NOT NULL,
  timezone text NOT NULL CHECK(length(timezone) BETWEEN 1 AND 128),
  capacity integer NOT NULL CHECK(capacity BETWEEN 1 AND 256),
  PRIMARY KEY (tenant_id,branch_id),
  FOREIGN KEY (tenant_id,branch_id) REFERENCES abc.branches
);
CREATE TABLE abc_calendar.services (
  tenant_id text NOT NULL, branch_id text NOT NULL, service_id text NOT NULL,
  duration_minutes integer NOT NULL CHECK(duration_minutes BETWEEN 1 AND 720),
  released boolean NOT NULL DEFAULT false,
  PRIMARY KEY (tenant_id,branch_id,service_id),
  FOREIGN KEY (tenant_id,branch_id) REFERENCES abc_calendar.branch_config
);
CREATE TABLE abc_calendar.admitted_clients (
  tenant_id text NOT NULL, branch_id text NOT NULL, client_id text NOT NULL,
  active boolean NOT NULL DEFAULT false,
  PRIMARY KEY (tenant_id,branch_id,client_id),
  FOREIGN KEY (tenant_id,branch_id) REFERENCES abc_calendar.branch_config
);
CREATE TABLE abc_calendar.staff_windows (
  tenant_id text NOT NULL, branch_id text NOT NULL, service_id text NOT NULL,
  specialist_id text NOT NULL, specialist_issuer text NOT NULL,
  opens_at timestamptz NOT NULL, closes_at timestamptz NOT NULL, qualified boolean NOT NULL DEFAULT false,
  CHECK (opens_at<closes_at),
  PRIMARY KEY (tenant_id,branch_id,service_id,specialist_id,specialist_issuer,opens_at),
  FOREIGN KEY (tenant_id,branch_id,service_id) REFERENCES abc_calendar.services
);
CREATE TABLE abc_calendar.appointments (
  appointment_id uuid PRIMARY KEY,
  tenant_id text NOT NULL, branch_id text NOT NULL, client_id text NOT NULL,
  specialist_id text NOT NULL, specialist_issuer text NOT NULL, service_id text NOT NULL,
  start_at timestamptz NOT NULL, end_at timestamptz NOT NULL, timezone text NOT NULL,
  state text NOT NULL CHECK (state IN ('REQUESTED','CONFIRMED','IN_SERVICE','COMPLETED','CANCELLED','BLOCKED')),
  record_version integer NOT NULL CHECK(record_version>=0),
  CHECK (start_at<end_at),
  UNIQUE (tenant_id,branch_id,appointment_id),
  FOREIGN KEY (tenant_id,branch_id,client_id) REFERENCES abc_calendar.admitted_clients,
  FOREIGN KEY (tenant_id,branch_id,service_id) REFERENCES abc_calendar.services,
  EXCLUDE USING gist (tenant_id WITH =, specialist_issuer WITH =, specialist_id WITH =,
      tstzrange(start_at,end_at,'[)') WITH &&) WHERE (state IN ('CONFIRMED','IN_SERVICE')),
  EXCLUDE USING gist (tenant_id WITH =, client_id WITH =,
      tstzrange(start_at,end_at,'[)') WITH &&) WHERE (state IN ('CONFIRMED','IN_SERVICE'))
);
CREATE INDEX calendar_branch_time ON abc_calendar.appointments(tenant_id,branch_id,start_at)
  WHERE state IN ('CONFIRMED','IN_SERVICE');
CREATE TABLE abc_calendar.receipts (
  tenant_id text NOT NULL, branch_id text NOT NULL, issuer text NOT NULL, subject text NOT NULL,
  operation text NOT NULL CHECK(operation IN ('CREATE','RESCHEDULE')),
  request_key text NOT NULL CHECK(length(request_key) BETWEEN 1 AND 128),
  appointment_id uuid NOT NULL, command jsonb NOT NULL, response jsonb NOT NULL,
  committed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(tenant_id,branch_id,issuer,subject,operation,request_key),
  FOREIGN KEY (tenant_id,branch_id,appointment_id) REFERENCES abc_calendar.appointments(tenant_id,branch_id,appointment_id)
);

ALTER TABLE abc_calendar.appointments ENABLE ROW LEVEL SECURITY;
ALTER TABLE abc_calendar.appointments FORCE ROW LEVEL SECURITY;
CREATE POLICY calendar_appointment_read ON abc_calendar.appointments FOR SELECT
  TO abc_calendar_runtime USING (EXISTS (
    SELECT 1 FROM abc.memberships m WHERE m.tenant_id=appointments.tenant_id AND m.branch_id=appointments.branch_id
      AND (m.role IN ('SALON_MANAGER','RECEPTION')
           OR (m.role='SPECIALIST' AND m.issuer=appointments.specialist_issuer AND m.subject=appointments.specialist_id))
  ));
-- The broker must count the whole branch; the runtime's direct reads remain narrower.
CREATE POLICY calendar_broker_capacity_read ON abc_calendar.appointments FOR SELECT TO abc_calendar_writer
  USING (EXISTS (
    SELECT 1 FROM abc.memberships m WHERE m.tenant_id=appointments.tenant_id AND m.branch_id=appointments.branch_id
      AND m.role IN ('SALON_MANAGER','RECEPTION','SPECIALIST')
  ));
CREATE POLICY calendar_appointment_create ON abc_calendar.appointments FOR INSERT TO abc_calendar_writer
  WITH CHECK (EXISTS (
    SELECT 1 FROM abc.memberships m WHERE m.tenant_id=appointments.tenant_id AND m.branch_id=appointments.branch_id
      AND (m.role IN ('SALON_MANAGER','RECEPTION')
           OR (m.role='SPECIALIST' AND m.issuer=appointments.specialist_issuer AND m.subject=appointments.specialist_id))
  ));
CREATE POLICY calendar_appointment_move ON abc_calendar.appointments FOR UPDATE TO abc_calendar_writer
  USING (EXISTS (
    SELECT 1 FROM abc.memberships m WHERE m.tenant_id=appointments.tenant_id AND m.branch_id=appointments.branch_id
      AND m.role IN ('SALON_MANAGER','RECEPTION')
  )) WITH CHECK (EXISTS (
    SELECT 1 FROM abc.memberships m WHERE m.tenant_id=appointments.tenant_id AND m.branch_id=appointments.branch_id
      AND m.role IN ('SALON_MANAGER','RECEPTION')
  ));
ALTER TABLE abc_calendar.receipts ENABLE ROW LEVEL SECURITY;
ALTER TABLE abc_calendar.receipts FORCE ROW LEVEL SECURITY;
CREATE POLICY calendar_own_receipts ON abc_calendar.receipts FOR ALL TO abc_calendar_writer
  USING (issuer=current_setting('abc.issuer',true) AND subject=current_setting('abc.subject',true))
  WITH CHECK (issuer=current_setting('abc.issuer',true) AND subject=current_setting('abc.subject',true));
GRANT SELECT ON abc_calendar.appointments TO abc_calendar_runtime,abc_calendar_writer;
GRANT SELECT ON abc_calendar.branch_config,abc_calendar.services,abc_calendar.admitted_clients,
  abc_calendar.staff_windows TO abc_calendar_writer;
GRANT INSERT ON abc_calendar.appointments TO abc_calendar_writer;
GRANT UPDATE (start_at,end_at,record_version) ON abc_calendar.appointments TO abc_calendar_writer;
GRANT SELECT,INSERT ON abc_calendar.receipts TO abc_calendar_writer;

CREATE FUNCTION abc_calendar.lock_branch(p_tenant text,p_branch text) RETURNS void
LANGUAGE sql SET search_path=pg_catalog
AS $$ SELECT pg_advisory_xact_lock(hashtextextended(jsonb_build_array(p_tenant,p_branch)::text,181045)) $$;
REVOKE ALL ON FUNCTION abc_calendar.lock_branch(text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION abc_calendar.lock_branch(text,text) TO abc_calendar_writer;

-- Changes in trusted capacity/release/admission inputs use the same branch lock as bookings.
CREATE FUNCTION abc_calendar.guard_config() RETURNS trigger LANGUAGE plpgsql
SET search_path=pg_catalog
AS $$
BEGIN
  IF TG_OP='DELETE' THEN
    PERFORM abc_calendar.lock_branch(OLD.tenant_id,OLD.branch_id);
    RETURN OLD;
  END IF;
  IF TG_OP='UPDATE' THEN
    IF (OLD.tenant_id,OLD.branch_id) IS DISTINCT FROM (NEW.tenant_id,NEW.branch_id) THEN
      RAISE EXCEPTION 'calendar_config_scope_immutable';
    END IF;
  END IF;
  PERFORM abc_calendar.lock_branch(NEW.tenant_id,NEW.branch_id);
  RETURN NEW;
END $$;
CREATE TRIGGER calendar_config_guard BEFORE INSERT OR UPDATE OR DELETE ON abc_calendar.branch_config
  FOR EACH ROW EXECUTE FUNCTION abc_calendar.guard_config();
CREATE TRIGGER calendar_service_guard BEFORE INSERT OR UPDATE OR DELETE ON abc_calendar.services
  FOR EACH ROW EXECUTE FUNCTION abc_calendar.guard_config();
CREATE TRIGGER calendar_client_guard BEFORE INSERT OR UPDATE OR DELETE ON abc_calendar.admitted_clients
  FOR EACH ROW EXECUTE FUNCTION abc_calendar.guard_config();
CREATE TRIGGER calendar_staff_guard BEFORE INSERT OR UPDATE OR DELETE ON abc_calendar.staff_windows
  FOR EACH ROW EXECUTE FUNCTION abc_calendar.guard_config();

CREATE FUNCTION abc_calendar.appointment_json(a abc_calendar.appointments) RETURNS jsonb
LANGUAGE sql STABLE SET search_path=pg_catalog
AS $$
  SELECT jsonb_build_object('appointment_id',a.appointment_id,'tenant_id',a.tenant_id,'branch_id',a.branch_id,
    'client_id',a.client_id,'specialist_id',a.specialist_id,'service_id',a.service_id,
    'start_at',to_char(a.start_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
    'end_at',to_char(a.end_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
    'timezone',a.timezone,'state',a.state,'record_version',a.record_version)
$$;
REVOKE ALL ON FUNCTION abc_calendar.appointment_json(abc_calendar.appointments) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION abc_calendar.appointment_json(abc_calendar.appointments)
  TO abc_calendar_runtime,abc_calendar_writer;

CREATE FUNCTION abc_calendar.apply_appointment(
  op text, t text, b text, target uuid, client text, staff text, service text,
  starts timestamptz, ends timestamptz, expected integer, reason_hash text, request text
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,abc_calendar
SET TimeZone='UTC' SET row_security=on
AS $$
DECLARE
  iss text:=current_setting('abc.issuer',true);
  sub text:=current_setting('abc.subject',true);
  manager boolean;
  a abc_calendar.appointments;
  prior abc_calendar.receipts;
  cfg abc_calendar.branch_config;
  service_minutes integer;
  staff_identity text;
  staff_issuers text[];
  intent jsonb;
  reply jsonb;
BEGIN
  IF op NOT IN ('CREATE','RESCHEDULE') OR op IS NULL OR target IS NULL OR starts IS NULL OR ends IS NULL
     OR NOT isfinite(starts) OR NOT isfinite(ends) OR ends<=starts OR request IS NULL
     OR request !~ '^[A-Za-z0-9_.:-]{1,128}$'
     OR (reason_hash IS NOT NULL AND reason_hash !~ '^[a-f0-9]{64}$') THEN
    RAISE EXCEPTION 'invalid_appointment';
  END IF;
  SELECT coalesce(bool_or(m.role IN ('SALON_MANAGER','RECEPTION')),false) INTO manager
    FROM abc.memberships m WHERE m.tenant_id=t AND m.branch_id=b;
  IF NOT manager AND (op='RESCHEDULE' OR NOT EXISTS (
    SELECT 1 FROM abc.memberships m WHERE m.tenant_id=t AND m.branch_id=b AND m.role='SPECIALIST'
      AND m.subject=staff
  )) THEN RAISE EXCEPTION 'appointment_role_denied'; END IF;

  PERFORM abc_calendar.lock_branch(t,b);
  -- Recheck authority after the serialization point, including idempotent retries.
  SELECT coalesce(bool_or(m.role IN ('SALON_MANAGER','RECEPTION')),false) INTO manager
    FROM abc.memberships m WHERE m.tenant_id=t AND m.branch_id=b;
  IF NOT manager AND (op='RESCHEDULE' OR NOT EXISTS (
    SELECT 1 FROM abc.memberships m WHERE m.tenant_id=t AND m.branch_id=b AND m.role='SPECIALIST'
      AND m.subject=staff
  )) THEN RAISE EXCEPTION 'appointment_role_denied'; END IF;

  intent:=jsonb_build_object('target',CASE WHEN op='RESCHEDULE' THEN target ELSE NULL END,
    'client',client,'staff',staff,'service',service,'start_at',starts,'end_at',ends,
    'expected',expected,'reason_sha256',reason_hash);
  SELECT * INTO prior FROM abc_calendar.receipts r WHERE r.tenant_id=t AND r.branch_id=b
    AND r.issuer=iss AND r.subject=sub AND r.operation=op AND r.request_key=request;
  IF FOUND THEN
    IF prior.command<>intent THEN RAISE EXCEPTION 'appointment_idempotency_conflict'; END IF;
    IF NOT EXISTS (SELECT 1 FROM abc_calendar.appointments x WHERE x.appointment_id=prior.appointment_id) THEN
      RAISE EXCEPTION 'appointment_not_found';
    END IF;
    RETURN prior.response;
  END IF;

  IF op='RESCHEDULE' THEN
    SELECT * INTO a FROM abc_calendar.appointments x WHERE x.appointment_id=target AND x.tenant_id=t AND x.branch_id=b;
    IF NOT FOUND THEN RAISE EXCEPTION 'appointment_not_found'; END IF;
    IF a.record_version IS DISTINCT FROM expected OR a.state<>'CONFIRMED' THEN
      RAISE EXCEPTION 'appointment_version_conflict';
    END IF;
    client:=a.client_id; staff:=a.specialist_id; service:=a.service_id; staff_identity:=a.specialist_issuer;
  END IF;
  SELECT * INTO cfg FROM abc_calendar.branch_config x WHERE x.tenant_id=t AND x.branch_id=b;
  IF NOT FOUND OR NOT EXISTS(SELECT 1 FROM pg_timezone_names z WHERE z.name=cfg.timezone) THEN
    RAISE EXCEPTION 'appointment_branch_not_ready';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM abc_calendar.admitted_clients x WHERE x.tenant_id=t AND x.branch_id=b
      AND x.client_id=client AND x.active) THEN RAISE EXCEPTION 'appointment_client_unavailable'; END IF;
  SELECT x.duration_minutes INTO service_minutes FROM abc_calendar.services x
    WHERE x.tenant_id=t AND x.branch_id=b AND x.service_id=service AND x.released;
  IF NOT FOUND THEN RAISE EXCEPTION 'appointment_service_unreleased'; END IF;
  IF ends-starts<>make_interval(mins=>service_minutes) THEN RAISE EXCEPTION 'appointment_duration_invalid'; END IF;
  SELECT array_agg(DISTINCT w.specialist_issuer) INTO staff_issuers FROM abc_calendar.staff_windows w
    WHERE w.tenant_id=t AND w.branch_id=b AND w.service_id=service AND w.specialist_id=staff AND w.qualified
      AND w.opens_at<=starts AND w.closes_at>=ends
      AND (manager OR w.specialist_issuer=iss)
      AND (staff_identity IS NULL OR w.specialist_issuer=staff_identity);
  IF coalesce(cardinality(staff_issuers),0)<>1 THEN RAISE EXCEPTION 'appointment_staff_unavailable'; END IF;
  staff_identity:=staff_issuers[1];

  -- Evaluate occupancy at every point where it can increase. Endpoints are half-open.
  IF EXISTS (
    WITH others AS (
      SELECT x.start_at,x.end_at FROM abc_calendar.appointments x
      WHERE x.tenant_id=t AND x.branch_id=b AND x.appointment_id<>target
        AND x.state IN ('CONFIRMED','IN_SERVICE') AND x.start_at<ends AND x.end_at>starts
    ), points AS (
      SELECT starts AS moment UNION SELECT o.start_at FROM others o WHERE o.start_at>starts
    )
    SELECT 1 FROM points p WHERE (SELECT count(*) FROM others o WHERE o.start_at<=p.moment AND o.end_at>p.moment)>=cfg.capacity
  ) THEN RAISE EXCEPTION 'appointment_capacity_conflict'; END IF;

  IF op='CREATE' THEN
    INSERT INTO abc_calendar.appointments VALUES
      (target,t,b,client,staff,staff_identity,service,starts,ends,cfg.timezone,'CONFIRMED',0) RETURNING * INTO a;
  ELSE
    UPDATE abc_calendar.appointments SET start_at=starts,end_at=ends,record_version=expected+1
      WHERE appointment_id=target AND record_version=expected RETURNING * INTO a;
    IF NOT FOUND THEN RAISE EXCEPTION 'appointment_version_conflict'; END IF;
  END IF;

  reply:=abc_calendar.appointment_json(a);
  INSERT INTO abc_calendar.receipts (tenant_id,branch_id,issuer,subject,operation,request_key,appointment_id,command,response)
    VALUES(t,b,iss,sub,op,request,target,intent,reply);
  RETURN reply;
END $$;
ALTER FUNCTION abc_calendar.apply_appointment(text,text,text,uuid,text,text,text,timestamptz,timestamptz,integer,text,text)
  OWNER TO abc_calendar_writer;
REVOKE ALL ON FUNCTION abc_calendar.apply_appointment(text,text,text,uuid,text,text,text,timestamptz,timestamptz,integer,text,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION abc_calendar.apply_appointment(text,text,text,uuid,text,text,text,timestamptz,timestamptz,integer,text,text)
  TO abc_calendar_runtime;
COMMIT;
