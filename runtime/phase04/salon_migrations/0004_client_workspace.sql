-- Minimal, same-branch name projection. Only a trusted catalog writer may populate it.
CREATE TABLE abc_calendar.client_directory (
  tenant_id text NOT NULL,
  branch_id text NOT NULL,
  client_id text NOT NULL,
  display_name text NOT NULL CHECK(length(display_name) BETWEEN 1 AND 120
     AND display_name=btrim(display_name) AND display_name !~ '[[:cntrl:]]'),
  PRIMARY KEY(tenant_id,branch_id,client_id),
  FOREIGN KEY(tenant_id,branch_id,client_id)
    REFERENCES abc_calendar.admitted_clients(tenant_id,branch_id,client_id)
);
ALTER TABLE abc_calendar.client_directory ENABLE ROW LEVEL SECURITY;
ALTER TABLE abc_calendar.client_directory FORCE ROW LEVEL SECURITY;
ALTER TABLE abc_calendar.admitted_clients ENABLE ROW LEVEL SECURITY;
ALTER TABLE abc_calendar.admitted_clients FORCE ROW LEVEL SECURITY;
CREATE POLICY calendar_client_directory_read ON abc_calendar.client_directory FOR SELECT
  TO abc_calendar_runtime USING (EXISTS(
    SELECT 1 FROM abc.memberships m WHERE m.tenant_id=client_directory.tenant_id
    AND m.branch_id=client_directory.branch_id AND m.role IN ('RECEPTION','SALON_MANAGER')));
CREATE POLICY calendar_client_admission_desk_read ON abc_calendar.admitted_clients FOR SELECT
  TO abc_calendar_runtime USING (EXISTS(
    SELECT 1 FROM abc.memberships m WHERE m.tenant_id=admitted_clients.tenant_id
    AND m.branch_id=admitted_clients.branch_id AND m.role IN ('RECEPTION','SALON_MANAGER')));
CREATE POLICY calendar_client_admission_writer_read ON abc_calendar.admitted_clients FOR SELECT
  TO abc_calendar_writer USING (EXISTS(
    SELECT 1 FROM abc.memberships m WHERE m.tenant_id=admitted_clients.tenant_id
    AND m.branch_id=admitted_clients.branch_id AND m.role IN ('RECEPTION','SALON_MANAGER','SPECIALIST')));
GRANT SELECT ON abc_calendar.client_directory,abc_calendar.admitted_clients TO abc_calendar_runtime;
CREATE INDEX client_appointment_history ON abc_calendar.appointments
  (tenant_id,branch_id,client_id,start_at DESC,appointment_id DESC);
