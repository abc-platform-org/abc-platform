-- Read-only branch metadata for the candidate agenda, scoped to active memberships.
ALTER TABLE abc_calendar.branch_config ENABLE ROW LEVEL SECURITY;
ALTER TABLE abc_calendar.branch_config FORCE ROW LEVEL SECURITY;
CREATE POLICY calendar_branch_metadata_read ON abc_calendar.branch_config FOR SELECT
  TO abc_calendar_runtime,abc_calendar_writer USING (EXISTS (
    SELECT 1 FROM abc.memberships m
      WHERE m.tenant_id=branch_config.tenant_id AND m.branch_id=branch_config.branch_id
        AND m.role IN ('SALON_MANAGER','RECEPTION','SPECIALIST')
  ));
GRANT SELECT (tenant_id,branch_id,timezone) ON abc_calendar.branch_config TO abc_calendar_runtime;
CREATE INDEX calendar_branch_agenda_end ON abc_calendar.appointments(tenant_id,branch_id,end_at);
