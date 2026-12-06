INSERT OR IGNORE INTO salons VALUES ('fixture:tehran','fixture:north',1);
CREATE TABLE IF NOT EXISTS fixture_commerce_receipts (
    tenant TEXT NOT NULL,
    branch TEXT NOT NULL,
    sequence INTEGER NOT NULL CHECK (sequence > 0),
    actor TEXT NOT NULL,
    request TEXT NOT NULL,
    payload TEXT NOT NULL,
    sha256 TEXT NOT NULL CHECK (length(sha256) = 64),
    PRIMARY KEY (tenant, branch, sequence),
    UNIQUE (tenant, branch, actor, request),
    FOREIGN KEY (tenant, branch) REFERENCES salons (tenant, branch)
);
CREATE TRIGGER IF NOT EXISTS fixture_commerce_no_update
BEFORE UPDATE ON fixture_commerce_receipts
BEGIN SELECT RAISE(ABORT, 'fixture commerce receipts are append-only'); END;
CREATE TRIGGER IF NOT EXISTS fixture_commerce_no_delete
BEFORE DELETE ON fixture_commerce_receipts
BEGIN SELECT RAISE(ABORT, 'fixture commerce receipts are append-only'); END;

CREATE TABLE IF NOT EXISTS fixture_material_events (
    tenant TEXT NOT NULL, branch TEXT NOT NULL, sequence INTEGER NOT NULL CHECK(sequence>0),
    request TEXT NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY(tenant,branch,sequence), UNIQUE(tenant,branch,request),
    FOREIGN KEY(tenant,branch) REFERENCES salons(tenant,branch)
);
CREATE TRIGGER IF NOT EXISTS fixture_material_no_update
BEFORE UPDATE ON fixture_material_events
BEGIN SELECT RAISE(ABORT,'fixture materials ledger is append-only'); END;
CREATE TRIGGER IF NOT EXISTS fixture_material_no_delete
BEFORE DELETE ON fixture_material_events
BEGIN SELECT RAISE(ABORT,'fixture materials ledger is append-only'); END;
