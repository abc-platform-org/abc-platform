CREATE TABLE IF NOT EXISTS fixture_proposals (
  id TEXT PRIMARY KEY, tenant TEXT NOT NULL, branch TEXT NOT NULL,
  appointment TEXT NOT NULL REFERENCES appointments(id), policy TEXT NOT NULL,
  source_sha TEXT NOT NULL, proposal_sha TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('PROPOSED','REJECTED','APPROVED','DONE','REVERSED')),
  UNIQUE(tenant,branch,appointment,policy)
);
CREATE TABLE IF NOT EXISTS fixture_followups (
  proposal TEXT PRIMARY KEY REFERENCES fixture_proposals(id),
  state TEXT NOT NULL CHECK(state IN ('OPEN','REVERSED'))
);
CREATE TABLE IF NOT EXISTS fixture_action_log (
  proposal TEXT REFERENCES fixture_proposals(id), step TEXT,
  tenant TEXT NOT NULL, branch TEXT NOT NULL, actor TEXT NOT NULL, command TEXT NOT NULL,
  payload TEXT NOT NULL,
  PRIMARY KEY(proposal,step), UNIQUE(tenant,branch,actor,command)
);
