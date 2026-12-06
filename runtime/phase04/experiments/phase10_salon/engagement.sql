CREATE TABLE IF NOT EXISTS fixture_engagement_events (
    tenant TEXT NOT NULL, branch TEXT NOT NULL, sequence INTEGER NOT NULL CHECK(sequence>0),
    actor TEXT NOT NULL, request TEXT NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY(tenant,branch,sequence), UNIQUE(tenant,branch,actor,request),
    FOREIGN KEY(tenant,branch) REFERENCES salons(tenant,branch)
);
CREATE TRIGGER IF NOT EXISTS fixture_engagement_no_update
BEFORE UPDATE ON fixture_engagement_events
BEGIN SELECT RAISE(ABORT,'fixture engagement is append-only'); END;
CREATE TRIGGER IF NOT EXISTS fixture_engagement_no_delete
BEFORE DELETE ON fixture_engagement_events
BEGIN SELECT RAISE(ABORT,'fixture engagement is append-only'); END;
