"""ENG02 deterministic offline consultation engine, synthetic data ONLY.

An independent SQLite local proof for validated, idempotent question/answer
progress. No medical advice, real clients, session state mutation, provider calls,
canonical outbox publication or claim of a released service pack.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import uuid

from .eng02_conflict_review import SCHEMA, allowed_choices, attach_cases, read_cases
from .store import DomainError, _nonempty

SYNTHETIC_SERVICE="synthetic:hair-color"
CLARIFICATION_REASONS=("GOAL_CONFIRMED_IN_CONSULTATION","PREFERENCE_CLARIFIED_BY_SPECIALIST")
FIXTURE_PATH=Path(__file__).with_name("eng02_synthetic_profiles.json")


def _stamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")


def _digest(v):
    return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


class ConsultationEngine:
    ENGINE_ID="ENG-02"
    def __init__(self, sqlite_path, authorized_sessions, profiles=None):
        if not callable(getattr(authorized_sessions,"get",None)):
            raise ValueError("authoritative_authenticated_session_store_required")
        self.sessions=authorized_sessions
        self.path=str(sqlite_path)
        cfg=profiles if profiles is not None else json.loads(FIXTURE_PATH.read_text())
        if (cfg.get("kind")!="SYNTHETIC_FIXTURE_NOT_APPROVED_SERVICE_PACK"
            or cfg.get("registry_version")!="eng02.synthetic.1"
            or not isinstance(cfg.get("profiles"),list)
            or len(cfg["profiles"])!=1):
            raise ValueError("synthetic_question_registry_not_validated")
        profile=cfg["profiles"][0]
        if (profile.get("service_id")!=SYNTHETIC_SERVICE
            or profile.get("enabled_for_real_clients") is not False
            or not _nonempty(profile.get("profile_version"))):
            raise ValueError("real_service_or_unknown_profile")
        self.profile=profile
        self.questions={}
        for q in profile.get("questions",[]):
            if (not isinstance(q,dict)
                or set(q)!={"question_id","field","text","reason","priority","critical","allowed_values"}
                or not all(_nonempty(q[k]) for k in ("question_id","field","text","reason"))
                or type(q["priority"]) is not int or not 1<=q["priority"]<=100
                or type(q["critical"]) is not bool
                or q["reason"] not in ("SAFETY_NECESSITY","DECISION_IMPACT")
                or not isinstance(q["allowed_values"],list) or not q["allowed_values"]
                or any(not _nonempty(x) for x in q["allowed_values"])
                or len(set(q["allowed_values"]))!=len(q["allowed_values"])
                or q["question_id"] in self.questions):
                raise ValueError("invalid_synthetic_question")
            self.questions[q["question_id"]]=q
        if not self.questions or len({q["field"] for q in self.questions.values()})!=len(self.questions):
            raise ValueError("invalid_question_fields")
        fields={q["field"]:q for q in self.questions.values()}
        for field in ("prior_treatment","sensitivity_flag"):
            q=fields.get(field)
            if (not q or not q["critical"] or q["reason"]!="SAFETY_NECESSITY"
                    or set(q["allowed_values"])!={"YES","NO","UNKNOWN"}):
                raise ValueError("invalid_required_safety_question")
        goal=fields.get("goal")
        if not goal or goal["critical"] or set(goal["allowed_values"])!={"SUBTLE","BOLD","UNSURE"}:
            raise ValueError("invalid_required_synthetic_goal")
        self.goal_question=goal["question_id"]
        self._initialize()

    def _connect(self):
        con=sqlite3.connect(self.path,timeout=10,isolation_level=None)
        con.row_factory=sqlite3.Row
        con.execute("PRAGMA busy_timeout=10000")
        con.execute("PRAGMA foreign_keys=ON")
        return con

    def _initialize(self):
        with self._connect() as con:
            con.execute("PRAGMA journal_mode=WAL")
            con.executescript("""
                CREATE TABLE IF NOT EXISTS eng02_answers (
                  tenant_id text NOT NULL, branch_id text NOT NULL,
                  session_id text NOT NULL, profile_version text NOT NULL,
                  question_id text NOT NULL, value text NOT NULL, source text NOT NULL,
                  actor_id text NOT NULL, answer_id text NOT NULL, created_at text NOT NULL,
                  PRIMARY KEY (tenant_id,session_id,profile_version,question_id)
                );
                CREATE TABLE IF NOT EXISTS eng02_receipts (
                  tenant_id text NOT NULL, session_id text NOT NULL,
                  actor_id text NOT NULL, operation_key text NOT NULL,
                  fingerprint text NOT NULL, response_json text NOT NULL,
                  PRIMARY KEY (tenant_id,session_id,actor_id,operation_key)
                );
                CREATE TABLE IF NOT EXISTS eng02_goal_clarifications (
                  tenant_id text NOT NULL, branch_id text NOT NULL, session_id text NOT NULL,
                  profile_version text NOT NULL, goal_answer_id text NOT NULL,
                  clarification_id text NOT NULL UNIQUE, value text NOT NULL CHECK(value IN ('SUBTLE','BOLD')),
                  reason text NOT NULL CHECK(reason IN ('GOAL_CONFIRMED_IN_CONSULTATION','PREFERENCE_CLARIFIED_BY_SPECIALIST')),
                  actor_id text NOT NULL, actor_issuer text NOT NULL, policy_decision_id text NOT NULL,
                  session_version integer NOT NULL, created_at text NOT NULL,
                  PRIMARY KEY(tenant_id,branch_id,session_id,profile_version)
                );
            """)
            con.executescript(SCHEMA)

    def _authorized(self,principal,session_id):
        sub,iss=getattr(principal,"subject",None),getattr(principal,"issuer",None)
        if not _nonempty(sub) or not isinstance(iss,str) or not iss.startswith("https://"):
            raise DomainError(401,"verified_identity_required")
        try: sid=str(uuid.UUID(session_id))
        except (TypeError,ValueError,AttributeError):
            raise DomainError(404,"not_found") from None
        session=self.sessions.get(principal,sid)
        if (not isinstance(session,dict) or session.get("session_id")!=sid
            or session.get("specialist_id")!=sub or not _nonempty(session.get("tenant_id"))
            or not _nonempty(session.get("branch_id"))):
            raise DomainError(403,"scope_not_authorized")
        if session.get("service_id") != SYNTHETIC_SERVICE:
            raise DomainError(403,"synthetic_service_only")
        if session.get("state") in ("CANCELLED","CLOSED","CLOSED_WITHOUT_DECISION","SAFETY_BLOCKED","PAUSED"):
            raise DomainError(409,"session_not_active")
        return session

    def _read_answers(self,con,s):
        rows=con.execute("""SELECT a.question_id,COALESCE(c.value,a.value) AS value,a.source,a.answer_id
                 FROM eng02_answers a LEFT JOIN eng02_goal_clarifications c
                  ON c.tenant_id=a.tenant_id AND c.branch_id=a.branch_id AND c.session_id=a.session_id
                  AND c.profile_version=a.profile_version AND c.goal_answer_id=a.answer_id
                  AND a.question_id=? AND a.value='UNSURE'
                 WHERE a.tenant_id=? AND a.branch_id=? AND a.session_id=? AND a.profile_version=?
                 ORDER BY a.question_id""",
                (self.goal_question,s["tenant_id"],s["branch_id"],s["session_id"],self.profile["profile_version"])).fetchall()
        return attach_cases({r["question_id"]:dict(r) for r in rows},
                            read_cases(con,s,self.profile["profile_version"]))

    def ordered_questions(self):
        return sorted(self.questions.values(),
                      key=lambda q:(not q["critical"],-q["priority"],q["question_id"]))

    def _progress(self,s,answers):
        order=self.ordered_questions()
        critical_unknowns=sorted(
            q["field"] for q in order if q["critical"] and q["question_id"] in answers
            and (answers[q["question_id"]]["value"]=="UNKNOWN"
                 or (q["field"]=="sensitivity_flag" and answers[q["question_id"]]["value"]=="YES"))
        )
        cases=[answers[q["question_id"]]["conflict"] for q in order
               if q["question_id"] in answers and answers[q["question_id"]].get("conflict")]
        open_cases=[case for case in cases if case["resolution_id"] is None]
        pending=[q for q in order if q["question_id"] not in answers]
        chosen=None
        stop=None
        if open_cases:
            readiness,stop="PROFESSIONAL_CHECK_REQUIRED","ANSWER_CONFLICT_REVIEW_REQUIRED"
        elif critical_unknowns:
            readiness,stop="PROFESSIONAL_CHECK_REQUIRED","SPECIALIST_REVIEW_REQUIRED"
        elif (not any(q["critical"] for q in pending)
              and answers.get(self.goal_question,{}).get("value")=="UNSURE"):
            # More preference questions do not resolve an explicitly unclear goal.
            readiness,stop="PROFESSIONAL_CHECK_REQUIRED","GOAL_CLARIFICATION_REQUIRED"
        elif pending:
            q=pending[0]
            readiness="NEEDS_QUESTIONS"
            chosen={
                "question_id":q["question_id"],
                "profile_version":self.profile["profile_version"],
                "session_id":s["session_id"],"service_id":SYNTHETIC_SERVICE,
                "text":q["text"],"reason":q["reason"],
                "evidence_gap_keys":[q["field"]],"state":"PROPOSED",
                "asked_by":"ABC","priority_reason":"STATIC_SYNTHETIC_REGISTRY"
            }
        else:
            readiness,stop="READY_FOR_RECOMMENDATION","SYNTHETIC_QUESTION_BUDGET_COMPLETE"
        result={"engine_id":self.ENGINE_ID,"readiness":readiness,
                "critical_unknown_keys":critical_unknowns,"next_question":chosen,
                "session_id":s["session_id"],"profile_version":self.profile["profile_version"],
                "stop_reason":stop}
        if stop=="GOAL_CLARIFICATION_REQUIRED":
            result["goal_clarification"]={
                "original_answer_id":answers[self.goal_question]["answer_id"],
                "allowed_values":["SUBTLE","BOLD"],
                "reason_codes":list(CLARIFICATION_REASONS),
            }
        result["answer_review"]={
            "reviewable":[{
                "answer_id":answers[q["question_id"]]["answer_id"],"question_id":q["question_id"],
                "text":q["text"],"value":answers[q["question_id"]]["value"],
                "alternatives":[v for v in q["allowed_values"]
                                if v!=answers[q["question_id"]]["value"]],
              } for q in order if q["question_id"] in answers and not answers[q["question_id"]].get("conflict")],
            "cases":[{**case,"question_text":self.questions[case["question_id"]]["text"],
                       "allowed_choices":allowed_choices(case,answers)} for case in cases],
        }
        return result

    def next(self,principal,session_id,*,include_review=False):
        s=self._authorized(principal,session_id)
        with self._connect() as con:
            con.execute("BEGIN")
            result=self._progress(s,self._read_answers(con,s))
            if not include_review:
                result.pop("answer_review",None)
            return result

    def record(self,principal,session_id,*,question_id,value,source,operation_key,
               expected_version=None, authorize_version=None, question_policy=None):
        s=self._authorized(principal,session_id)
        if (not isinstance(question_id,str) or question_id not in self.questions
                or source not in ("CLIENT","SPECIALIST")
                or not isinstance(value,str) or value not in self.questions[question_id]["allowed_values"]):
            raise DomainError(400,"invalid_synthetic_answer")
        if not isinstance(operation_key,str) or not 8<=len(operation_key)<=128:
            raise DomainError(400,"invalid_idempotency_key")
        request={"question_id":question_id,"value":value,"source":source,
                 "session_id":s["session_id"],"profile_version":self.profile["profile_version"]}
        guarded = any(value is not None for value in (expected_version, authorize_version, question_policy))
        if guarded:
            if type(expected_version) is not int or expected_version < 0:
                raise DomainError(400, "invalid_expected_state_version")
            if not callable(authorize_version) or question_policy is None:
                raise DomainError(503, "question_authority_unavailable")
            request["expected_state_version"] = expected_version
        fingerprint=_digest(request)
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            try:
                if guarded:
                    # The scoped lookup and answer/receipt use the same SQLite write lock.
                    s = authorize_version(con, s["session_id"], expected_version)
                key=(s["tenant_id"],s["session_id"],principal.subject,operation_key)
                prior=con.execute("""SELECT fingerprint,response_json FROM eng02_receipts
                           WHERE tenant_id=? AND session_id=? AND actor_id=? AND operation_key=?""",
                          key).fetchone()
                if prior:
                    if prior["fingerprint"]!=fingerprint:
                        raise DomainError(409,"idempotency_payload_conflict")
                    con.execute("COMMIT")
                    return json.loads(prior["response_json"])
                answers=self._read_answers(con,s)
                existing=answers.get(question_id)
                if existing:
                    if existing["value"]!=value or existing["source"]!=source:
                        raise DomainError(409,"answer_conflict_requires_professional_review")
                    raise DomainError(409,"question_already_answered_use_original_key")
                # Enforce question order, including critical-first priority.
                proposed=self._progress(s,answers)["next_question"]
                expected=proposed["question_id"] if proposed else None
                if guarded:
                    decision = question_policy.evaluate(
                        command_id=f'{s["tenant_id"]}:{s["session_id"]}:{operation_key}',
                        tenant_id=s["tenant_id"], session_id=s["session_id"],
                        service_id=s["service_id"], state=s["state"],
                        answers={qid: answer["value"] for qid, answer in answers.items()},
                        question_id=question_id, expected_question=expected,
                        profile_version=self.profile["profile_version"])
                    question_policy.require_allow(decision)
                if expected!=question_id:
                    raise DomainError(409,"question_sequence_or_safety_block")
                aid=str(uuid.uuid4())
                now=_stamp()
                con.execute("""INSERT INTO eng02_answers
                    (tenant_id,branch_id,session_id,profile_version,question_id,
                     value,source,actor_id,answer_id,created_at)
                     VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (s["tenant_id"],s["branch_id"],s["session_id"],self.profile["profile_version"],
                     question_id,value,source,principal.subject,aid,now))
                reply={"answer_id":aid,"question_id":question_id,"status":"RECORDED_SYNTHETIC",
                       "session_id":s["session_id"],"profile_version":self.profile["profile_version"]}
                con.execute("""INSERT INTO eng02_receipts
                     (tenant_id,session_id,actor_id,operation_key,fingerprint,response_json)
                     VALUES(?,?,?,?,?,?)""",(*key,fingerprint,json.dumps(reply)))
                con.execute("COMMIT")
                return reply
            except BaseException:
                con.execute("ROLLBACK")
                raise

    def clarify_goal(self,principal,session_id,*,goal_answer_id,value,reason,operation_key,
                     expected_version,authorize_version,question_policy):
        s=self._authorized(principal,session_id)
        if (value not in ("SUBTLE","BOLD") or reason not in CLARIFICATION_REASONS
                or type(goal_answer_id) is not str or len(goal_answer_id)!=36
                or type(expected_version) is not int or expected_version<0
                or type(operation_key) is not str or not 8<=len(operation_key)<=128):
            raise DomainError(400,"invalid_goal_clarification")
        if (not callable(authorize_version)
                or not callable(getattr(question_policy,"evaluate_goal_clarification",None))):
            raise DomainError(503,"question_authority_unavailable")
        profile=self.profile["profile_version"]
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            try:
                verified=authorize_version(con,s["session_id"],expected_version)
                if (verified["state"]!="CREATED" or verified.get("state_version")!=expected_version
                        or verified.get("service_id")!=SYNTHETIC_SERVICE
                        or any(verified[k]!=s[k] for k in ("tenant_id","branch_id","session_id","specialist_id"))):
                    raise DomainError(403,"scope_not_authorized")
                s=verified
                key=(s["tenant_id"],s["session_id"],principal.subject,operation_key)
                fingerprint=_digest({"operation":"GOAL_CLARIFICATION","goal_answer_id":goal_answer_id,
                    "value":value,"reason":reason,"expected_version":expected_version,
                    "profile":profile,"issuer":principal.issuer,"branch":s["branch_id"]})
                prior=con.execute("""SELECT fingerprint,response_json FROM eng02_receipts
                    WHERE tenant_id=? AND session_id=? AND actor_id=? AND operation_key=?""",key).fetchone()
                if prior:
                    if prior["fingerprint"]!=fingerprint:
                        raise DomainError(409,"idempotency_payload_conflict")
                    con.execute("COMMIT")
                    return json.loads(prior["response_json"])
                answers=self._read_answers(con,s)
                progress=self._progress(s,answers)
                if (progress["stop_reason"]!="GOAL_CLARIFICATION_REQUIRED"
                        or progress["goal_clarification"]["original_answer_id"]!=goal_answer_id):
                    raise DomainError(409,"goal_clarification_not_allowed")
                decision=question_policy.evaluate_goal_clarification(
                    command_id=f'{s["tenant_id"]}:{s["session_id"]}:goal:{operation_key}',
                    tenant_id=s["tenant_id"],session_id=s["session_id"],service_id=s["service_id"],
                    state=s["state"],profile_version=profile,
                    answers={qid: answer["value"] for qid,answer in answers.items()})
                question_policy.require_allow(decision)
                cid=str(uuid.uuid4())
                con.execute("""INSERT INTO eng02_goal_clarifications
                    (tenant_id,branch_id,session_id,profile_version,goal_answer_id,clarification_id,
                     value,reason,actor_id,actor_issuer,policy_decision_id,session_version,created_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (s["tenant_id"],s["branch_id"],s["session_id"],profile,goal_answer_id,cid,
                     value,reason,principal.subject,principal.issuer,decision["policy_decision_id"],
                     expected_version,_stamp()))
                reply={"clarification_id":cid,"original_answer_id":goal_answer_id,
                       "status":"CLARIFIED_SYNTHETIC","session_id":s["session_id"],
                       "profile_version":profile}
                con.execute("""INSERT INTO eng02_receipts
                    (tenant_id,session_id,actor_id,operation_key,fingerprint,response_json)
                    VALUES (?,?,?,?,?,?)""",(*key,fingerprint,json.dumps(reply)))
                con.execute("COMMIT")
                return reply
            except BaseException:
                con.execute("ROLLBACK")
                raise

    def review_answer(self,principal,session_id,*,operation,body,operation_key,
                      expected_version,authorize_version,question_policy):
        original=self._authorized(principal,session_id)
        keys={"report":{"answer_id","submitted_value"},
              "resolve":{"conflict_id","choice"}}
        if (operation not in keys or not isinstance(body,dict) or set(body)!=keys[operation]
                or any(type(v) is not str or not 1<=len(v)<=40 for v in body.values())
                or type(operation_key) is not str or not 8<=len(operation_key)<=128
                or type(expected_version) is not int or expected_version<0):
            raise DomainError(400,"invalid_answer_review")
        if not callable(authorize_version) or question_policy is None:
            raise DomainError(503,"question_authority_unavailable")
        profile=self.profile["profile_version"]
        with self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            try:
                s=authorize_version(con,original["session_id"],expected_version)
                if (s.get("state")!="CREATED" or s.get("state_version")!=expected_version
                        or s.get("service_id")!=SYNTHETIC_SERVICE
                        or any(s.get(k)!=original[k] for k in ("tenant_id","branch_id","session_id","specialist_id"))):
                    raise DomainError(403,"scope_not_authorized")
                key=(s["tenant_id"],s["session_id"],principal.subject,operation_key)
                fingerprint=_digest({"operation":"ANSWER_REVIEW:"+operation,
                    "body":body,"version":expected_version,"profile":profile,
                    "issuer":principal.issuer,"branch":s["branch_id"]})
                prior=con.execute("""SELECT fingerprint,response_json FROM eng02_receipts
                    WHERE tenant_id=? AND session_id=? AND actor_id=? AND operation_key=?""",key).fetchone()
                if prior:
                    if prior["fingerprint"]!=fingerprint:
                        raise DomainError(409,"idempotency_payload_conflict")
                    con.execute("COMMIT")
                    return json.loads(prior["response_json"])
                answers=self._read_answers(con,s)
                if operation=="report":
                    match=next(((qid,a) for qid,a in answers.items()
                                if a["answer_id"]==body["answer_id"]),None)
                    if not match:
                        raise DomainError(404,"not_found")
                    qid,a=match
                    q=self.questions[qid]
                    if a.get("conflict"):
                        raise DomainError(409,"answer_review_already_recorded")
                    if body["submitted_value"] not in q["allowed_values"] or body["submitted_value"]==a["value"]:
                        raise DomainError(400,"invalid_new_answer")
                    cid=str(uuid.uuid4())
                    con.execute("""INSERT INTO eng02_answer_conflicts
                        (conflict_id,tenant_id,branch_id,session_id,profile_version,question_id,
                         answer_id,previous_value,submitted_value,critical,actor_id,actor_issuer,
                         session_version,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (cid,s["tenant_id"],s["branch_id"],s["session_id"],profile,qid,
                         a["answer_id"],a["value"],body["submitted_value"],int(q["critical"]),
                         principal.subject,principal.issuer,expected_version,_stamp()))
                    reply={"status":"ANSWER_CONFLICT_REVIEW_REQUIRED","conflict_id":cid}
                else:
                    case=next((a["conflict"] for a in answers.values()
                               if a.get("conflict",{}).get("conflict_id")==body["conflict_id"]),None)
                    if not case:
                        raise DomainError(404,"not_found")
                    choice=body["choice"]
                    if choice not in allowed_choices(case,answers):
                        raise DomainError(409,"answer_resolution_not_allowed")
                    decision=question_policy.evaluate_answer_conflict_resolution(
                        command_id=f'{s["tenant_id"]}:{s["session_id"]}:resolve:{operation_key}',
                        tenant_id=s["tenant_id"],session_id=s["session_id"],service_id=s["service_id"],
                        state=s["state"],profile_version=profile,question_id=case["question_id"],
                        answers={qid:a["value"] for qid,a in answers.items()})
                    question_policy.require_allow(decision)
                    selected=case["previous_value"] if choice=="KEEP_PREVIOUS" else case["submitted_value"]
                    rid=str(uuid.uuid4())
                    con.execute("""INSERT INTO eng02_conflict_resolutions
                        (conflict_id,resolution_id,selected_value,choice,actor_id,actor_issuer,
                         session_version,policy_decision_id,created_at) VALUES (?,?,?,?,?,?,?,?,?)""",
                        (case["conflict_id"],rid,selected,choice,principal.subject,principal.issuer,
                         expected_version,decision["policy_decision_id"],_stamp()))
                    reply={"status":"PREFERENCE_CONFLICT_RESOLVED_SYNTHETIC",
                           "conflict_id":case["conflict_id"],"resolution_id":rid}
                con.execute("""INSERT INTO eng02_receipts
                    (tenant_id,session_id,actor_id,operation_key,fingerprint,response_json)
                    VALUES (?,?,?,?,?,?)""",(*key,fingerprint,json.dumps(reply)))
                con.execute("COMMIT")
                return reply
            except BaseException:
                con.execute("ROLLBACK")
                raise

    def profile_snapshot(self,principal,session_id):
        s=self._authorized(principal,session_id)
        with self._connect() as con:
            con.execute("BEGIN")
            answers=self._read_answers(con,s)
        next_state=self._progress(s,answers)
        return {
            "session_id":s["session_id"],"service_id":SYNTHETIC_SERVICE,
            "question_profile_version":self.profile["profile_version"],
            "answer_ids":[answers[x]["answer_id"] for x in sorted(answers)],
            "evidence_ids":[],"readiness":next_state["readiness"],
            "critical_unknown_keys":next_state["critical_unknown_keys"],
            "updated_at":_stamp()
        }
