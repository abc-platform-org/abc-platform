-- Disposable local Salon OS bridge. ENG-01 remains the only session writer.
CREATE ROLE abc_calendar_consult_reader NOLOGIN NOINHERIT NOSUPERUSER NOCREATEROLE NOBYPASSRLS;
GRANT USAGE ON SCHEMA abc_calendar TO abc_calendar_consult_reader;
GRANT USAGE ON SCHEMA abc TO abc_calendar_consult_reader;
GRANT SELECT ON abc.memberships TO abc_calendar_consult_reader;
GRANT SELECT (appointment_id,tenant_id,branch_id,specialist_issuer,specialist_id,client_id,service_id,state)
 ON abc_calendar.appointments TO abc_calendar_consult_reader;
GRANT SELECT (tenant_id,branch_id,client_id,active)
 ON abc_calendar.admitted_clients TO abc_calendar_consult_reader;
GRANT EXECUTE ON FUNCTION abc_calendar.lock_branch(text,text) TO abc_calendar_consult_reader;
CREATE POLICY calendar_consult_membership ON abc.memberships FOR SELECT TO abc_calendar_consult_reader
 USING (active AND role='SPECIALIST' AND issuer=current_setting('abc.issuer',true)
    AND subject=current_setting('abc.subject',true)
    AND tenant_id=current_setting('abc.tenant',true) AND branch_id=current_setting('abc.branch',true));
CREATE POLICY calendar_consult_appointment ON abc_calendar.appointments FOR SELECT TO abc_calendar_consult_reader
 USING (specialist_issuer=current_setting('abc.issuer',true)
    AND specialist_id=current_setting('abc.subject',true)
    AND state IN ('CONFIRMED','IN_SERVICE')
    AND EXISTS(SELECT 1 FROM abc.memberships m WHERE m.tenant_id=appointments.tenant_id
               AND m.branch_id=appointments.branch_id));
CREATE POLICY calendar_consult_admission ON abc_calendar.admitted_clients FOR SELECT TO abc_calendar_consult_reader
 USING (active AND EXISTS(SELECT 1 FROM abc.memberships m WHERE m.tenant_id=admitted_clients.tenant_id
                          AND m.branch_id=admitted_clients.branch_id));
CREATE FUNCTION abc.salon_consultation_appointment(p_appointment uuid) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog
AS $$
DECLARE
  reply jsonb;
  t text:=current_setting('abc.tenant',true);
  b text:=current_setting('abc.branch',true);
BEGIN
  IF p_appointment IS NULL OR NOT EXISTS (SELECT 1 FROM abc.memberships m
       WHERE m.tenant_id=t AND m.branch_id=b) THEN
    RETURN NULL;
  END IF;
  -- A supported move or admission change holds the same lock. The caller
  -- keeps it through the original ENG-01 create broker and commit.
  PERFORM abc_calendar.lock_branch(t,b);
  SELECT jsonb_build_object('appointment_id',a.appointment_id::text,'branch_id',a.branch_id,
      'client_id',a.client_id,'service_id',a.service_id,'scope','IN_SALON_SHARED_SCREEN') INTO reply
    FROM abc_calendar.appointments a
    JOIN abc_calendar.admitted_clients c USING (tenant_id,branch_id,client_id)
    WHERE a.appointment_id=p_appointment AND a.tenant_id=t AND a.branch_id=b;
  RETURN reply;
END $$;
ALTER FUNCTION abc.salon_consultation_appointment(uuid) OWNER TO abc_calendar_consult_reader;
REVOKE ALL ON FUNCTION abc.salon_consultation_appointment(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION abc.salon_consultation_appointment(uuid) TO abc_app;
