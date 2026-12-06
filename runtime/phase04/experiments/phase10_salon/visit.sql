CREATE TABLE IF NOT EXISTS fixture_visit_completion (
    tenant TEXT NOT NULL, branch TEXT NOT NULL, visit TEXT NOT NULL,
    actor TEXT NOT NULL, request TEXT NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY (tenant, branch, visit),
    UNIQUE (tenant, branch, actor, request),
    FOREIGN KEY (visit) REFERENCES appointments(id),
    FOREIGN KEY (tenant, branch) REFERENCES salons(tenant, branch)
);
CREATE TABLE IF NOT EXISTS fixture_visit_invoice (
    tenant TEXT NOT NULL, branch TEXT NOT NULL, visit TEXT NOT NULL,
    sequence INTEGER NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY (tenant, branch, visit),
    UNIQUE (tenant, branch, sequence),
    FOREIGN KEY (tenant, branch, visit) REFERENCES fixture_visit_completion(tenant, branch, visit),
    FOREIGN KEY (tenant, branch, sequence) REFERENCES fixture_commerce_receipts(tenant, branch, sequence)
);
CREATE TRIGGER IF NOT EXISTS fixture_visit_completion_no_update
BEFORE UPDATE ON fixture_visit_completion
BEGIN SELECT RAISE(ABORT, 'fixture completion is append-only'); END;
CREATE TRIGGER IF NOT EXISTS fixture_visit_completion_no_delete
BEFORE DELETE ON fixture_visit_completion
BEGIN SELECT RAISE(ABORT, 'fixture completion is append-only'); END;
CREATE TRIGGER IF NOT EXISTS fixture_visit_invoice_no_update
BEFORE UPDATE ON fixture_visit_invoice
BEGIN SELECT RAISE(ABORT, 'fixture invoice link is append-only'); END;
CREATE TRIGGER IF NOT EXISTS fixture_visit_invoice_no_delete
BEFORE DELETE ON fixture_visit_invoice
BEGIN SELECT RAISE(ABORT, 'fixture invoice link is append-only'); END;
CREATE TRIGGER IF NOT EXISTS fixture_visit_invoiced_no_appointment_edit
BEFORE UPDATE ON appointments
WHEN EXISTS (
    SELECT 1 FROM fixture_visit_invoice
    WHERE tenant=OLD.tenant AND branch=OLD.branch AND visit=OLD.id
)
BEGIN SELECT RAISE(ABORT, 'FIXTURE_VISIT_ALREADY_INVOICED'); END;
