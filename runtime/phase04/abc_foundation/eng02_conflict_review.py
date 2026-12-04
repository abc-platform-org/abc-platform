"""Local preview records for a one-case-per-answer disagreement workflow."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS eng02_answer_conflicts (
  conflict_id TEXT PRIMARY KEY NOT NULL,
  tenant_id TEXT NOT NULL, branch_id TEXT NOT NULL, session_id TEXT NOT NULL,
  profile_version TEXT NOT NULL, question_id TEXT NOT NULL, answer_id TEXT NOT NULL,
  previous_value TEXT NOT NULL, submitted_value TEXT NOT NULL,
  critical INTEGER NOT NULL CHECK(critical IN (0,1)),
  actor_id TEXT NOT NULL, actor_issuer TEXT NOT NULL, session_version INTEGER NOT NULL,
  created_at TEXT NOT NULL, CHECK(previous_value <> submitted_value),
  UNIQUE(tenant_id,branch_id,session_id,profile_version,answer_id)
);
CREATE TABLE IF NOT EXISTS eng02_conflict_resolutions (
  conflict_id TEXT PRIMARY KEY NOT NULL REFERENCES eng02_answer_conflicts(conflict_id),
  resolution_id TEXT UNIQUE NOT NULL, selected_value TEXT NOT NULL,
  choice TEXT NOT NULL CHECK(choice IN ('KEEP_PREVIOUS','USE_SUBMITTED')),
  actor_id TEXT NOT NULL, actor_issuer TEXT NOT NULL, session_version INTEGER NOT NULL,
  policy_decision_id TEXT NOT NULL, created_at TEXT NOT NULL
);
"""


def read_cases(con, scope, profile):
    return {r["answer_id"]:dict(r) for r in con.execute("""
        SELECT c.conflict_id,c.question_id,c.answer_id,c.previous_value,c.submitted_value,
               c.critical,r.choice,r.selected_value,r.resolution_id
        FROM eng02_answer_conflicts c LEFT JOIN eng02_conflict_resolutions r USING(conflict_id)
        WHERE c.tenant_id=? AND c.branch_id=? AND c.session_id=? AND c.profile_version=?
        ORDER BY c.question_id
        """,(scope["tenant_id"],scope["branch_id"],scope["session_id"],profile))}


def allowed_choices(case, answers):
    """Never attempt to resolve a safety case or reinterpret an unclear goal."""
    if (case["critical"] or case["resolution_id"]
            or any(a.get("conflict",{}).get("critical")
                   and not a["conflict"]["resolution_id"] for a in answers.values())
            or answers.get("synthetic:prior-treatment",{}).get("value") not in ("YES","NO")
            or answers.get("synthetic:sensitivity",{}).get("value")!="NO"):
        return []
    if case["question_id"]=="synthetic:desired-goal":
        return ["KEEP_PREVIOUS","USE_SUBMITTED"] if {
            case["previous_value"],case["submitted_value"]}=={"SUBTLE","BOLD"} else []
    return ["KEEP_PREVIOUS","USE_SUBMITTED"] if case["question_id"]=="synthetic:maintenance" else []


def attach_cases(answers, cases):
    for a in answers.values():
        c=cases.get(a["answer_id"])
        if c is not None:
            a["conflict"]=c
            if c["selected_value"] is not None and not c["critical"]:
                a["value"]=c["selected_value"]
    return answers
