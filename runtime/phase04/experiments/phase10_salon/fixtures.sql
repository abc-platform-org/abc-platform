CREATE TABLE IF NOT EXISTS salons (
    tenant TEXT, branch TEXT, capacity INTEGER NOT NULL CHECK(capacity>0),
    PRIMARY KEY(tenant,branch)
);
CREATE TABLE IF NOT EXISTS clients (
    tenant TEXT, branch TEXT, client TEXT, consent INTEGER NOT NULL CHECK(consent IN (0,1)),
    consent_revision INTEGER NOT NULL,
    PRIMARY KEY(tenant,branch,client),
    FOREIGN KEY(tenant,branch) REFERENCES salons
);
CREATE TABLE IF NOT EXISTS services (
    tenant TEXT, branch TEXT, service TEXT, minutes INTEGER NOT NULL CHECK(minutes>0 AND minutes%15=0),
    PRIMARY KEY(tenant,branch,service),
    FOREIGN KEY(tenant,branch) REFERENCES salons
);
CREATE TABLE IF NOT EXISTS staff (
    tenant TEXT, branch TEXT, worker TEXT, service TEXT, qualified INTEGER NOT NULL CHECK(qualified IN (0,1)),
    starts INTEGER NOT NULL, ends INTEGER NOT NULL,
    PRIMARY KEY(tenant,branch,worker,service),
    FOREIGN KEY(tenant,branch,service) REFERENCES services
);
CREATE TABLE IF NOT EXISTS appointments (
    id TEXT PRIMARY KEY, tenant TEXT NOT NULL, branch TEXT NOT NULL, client TEXT NOT NULL,
    worker TEXT NOT NULL, service TEXT NOT NULL, starts INTEGER NOT NULL, ends INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('FIXTURE_CONFIRMED','FIXTURE_CANCELLED')),
    CHECK(starts<ends),
    FOREIGN KEY(tenant,branch,client) REFERENCES clients,
    FOREIGN KEY(tenant,branch,worker,service) REFERENCES staff
);
CREATE INDEX IF NOT EXISTS salon_time ON appointments(tenant,branch,state,starts,ends);
CREATE TABLE IF NOT EXISTS receipts (
    tenant TEXT, branch TEXT, actor TEXT, request TEXT,
    command_hash TEXT NOT NULL, appointment TEXT NOT NULL REFERENCES appointments(id),
    operation TEXT NOT NULL CHECK(operation IN ('BOOK','MOVE','CANCEL')),
    payload TEXT NOT NULL,
    PRIMARY KEY(tenant,branch,actor,request)
);
INSERT OR IGNORE INTO salons VALUES ('fixture:tehran','fixture:central',2),('fixture:other','fixture:east',1);
INSERT OR IGNORE INTO clients VALUES
 ('fixture:tehran','fixture:central','fixture:c1',1,1),
 ('fixture:tehran','fixture:central','fixture:c2',1,1),
 ('fixture:tehran','fixture:central','fixture:c3',1,1),
 ('fixture:tehran','fixture:central','fixture:c4',0,1),
 ('fixture:other','fixture:east','fixture:c5',1,1);
INSERT OR IGNORE INTO services VALUES
 ('fixture:tehran','fixture:central','fixture:haircut',30),
 ('fixture:other','fixture:east','fixture:haircut',30);
INSERT OR IGNORE INTO staff VALUES
 ('fixture:tehran','fixture:central','fixture:s1','fixture:haircut',1,540,720),
 ('fixture:tehran','fixture:central','fixture:s2','fixture:haircut',1,540,720),
 ('fixture:tehran','fixture:central','fixture:s3','fixture:haircut',1,540,720),
 ('fixture:tehran','fixture:central','fixture:trainee','fixture:haircut',0,540,720),
 ('fixture:other','fixture:east','fixture:s5','fixture:haircut',1,540,720);

-- Additional synthetic branch and versioned operational settings (independent of receipts).
INSERT OR IGNORE INTO salons VALUES ('fixture:tehran','fixture:north',1);
INSERT OR IGNORE INTO clients VALUES ('fixture:tehran','fixture:north','fixture:n1',1,1);
INSERT OR IGNORE INTO services VALUES ('fixture:tehran','fixture:north','fixture:haircut',30);
INSERT OR IGNORE INTO staff VALUES ('fixture:tehran','fixture:north','fixture:north-s1','fixture:haircut',1,540,720);
CREATE TABLE IF NOT EXISTS fixture_branch_policy_events (
    tenant TEXT NOT NULL, branch TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>0),
    request TEXT NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY(tenant,branch,revision), UNIQUE(tenant,branch,request),
    FOREIGN KEY(tenant,branch) REFERENCES salons(tenant,branch)
);
CREATE TRIGGER IF NOT EXISTS fixture_branch_policy_no_update
BEFORE UPDATE ON fixture_branch_policy_events
BEGIN SELECT RAISE(ABORT,'fixture branch policy is append-only'); END;
CREATE TRIGGER IF NOT EXISTS fixture_branch_policy_no_delete
BEFORE DELETE ON fixture_branch_policy_events
BEGIN SELECT RAISE(ABORT,'fixture branch policy is append-only'); END;
