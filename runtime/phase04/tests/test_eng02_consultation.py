"""ENG02 synthetic-only golden scenarios and negative security tests."""
import json
from pathlib import Path
import tempfile
import uuid
import unittest
from concurrent.futures import ThreadPoolExecutor

from abc_foundation.eng02_consultation import ConsultationEngine,SYNTHETIC_SERVICE,FIXTURE_PATH
from abc_foundation.oidc import Principal
from abc_foundation.store import DomainError

ISS="https://identity.example.test/realms/abc"

class ScopeStore:
    def __init__(self):
        self.sid=str(uuid.uuid4())
        self.principal=Principal("specialist-a",ISS)
        self.tenant="tenant-a"
        self.branch="branch-a"
        self.state="CREATED"
        self.service=SYNTHETIC_SERVICE
    def get(self,p,sid):
        if p!=self.principal or sid!=self.sid:
            raise DomainError(404,"not_found")
        return {"session_id":self.sid,"tenant_id":self.tenant,"branch_id":self.branch,
                "specialist_id":self.principal.subject,"state":self.state,
                "service_id":self.service}


class ConsultationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=self.temp.name+"/eng02.sqlite"
        self.scope=ScopeStore()
        self.e=ConsultationEngine(self.path,self.scope)
        self.p=self.scope.principal
        self.sid=self.scope.sid

    def question(self):
        return self.e.next(self.p,self.sid)["next_question"]

    def record(self,value,source="CLIENT",key=None):
        q=self.question()
        return self.e.record(self.p,self.sid,question_id=q["question_id"],
                             value=value,source=source,operation_key=key or "answer-"+uuid.uuid4().hex)

    def test_critical_questions_first_and_profile_schema(self):
        self.assertEqual(self.question()["question_id"],"synthetic:prior-treatment")
        self.record("NO")
        self.assertEqual(self.question()["question_id"],"synthetic:sensitivity")
        self.record("NO")
        self.assertEqual(self.question()["question_id"],"synthetic:desired-goal")
        self.record("SUBTLE")
        self.assertEqual(self.question()["question_id"],"synthetic:maintenance")
        self.record("LOW")
        result=self.e.next(self.p,self.sid)
        self.assertEqual(result["readiness"],"READY_FOR_RECOMMENDATION")
        self.assertIsNone(result["next_question"])
        snapshot=self.e.profile_snapshot(self.p,self.sid)
        self.assertEqual(len(snapshot["answer_ids"]),4)
        self.assertEqual(snapshot["evidence_ids"],[])
        self.assertEqual(snapshot["service_id"],SYNTHETIC_SERVICE)

    def test_unknown_prior_treatment_requires_specialist(self):
        self.record("UNKNOWN")
        result=self.e.next(self.p,self.sid)
        self.assertEqual(result["readiness"],"PROFESSIONAL_CHECK_REQUIRED")
        self.assertIn("prior_treatment",result["critical_unknown_keys"])
        self.assertIsNone(result["next_question"])
        with self.assertRaises(DomainError):
            self.e.record(self.p,self.sid,question_id="synthetic:sensitivity",
                          value="NO",source="CLIENT",operation_key="answer-after-unknown")

    def test_sensitivity_flag_is_escalated_never_auto_diagnosed(self):
        self.record("YES" if False else "NO")
        self.record("YES")
        result=self.e.next(self.p,self.sid)
        self.assertEqual(result["readiness"],"PROFESSIONAL_CHECK_REQUIRED")
        self.assertIn("sensitivity_flag",result["critical_unknown_keys"])
        self.assertIsNone(result["next_question"])

    def test_idempotent_replay_returns_same_answer_record(self):
        q=self.question()
        args={"question_id":q["question_id"],"value":"NO","source":"CLIENT",
              "operation_key":"answer-same-id"}
        a=self.e.record(self.p,self.sid,**args)
        b=self.e.record(self.p,self.sid,**args)
        self.assertEqual(a,b)
        with self.assertRaises(DomainError) as ctx:
            self.e.record(self.p,self.sid,**{**args,"value":"YES"})
        self.assertEqual(ctx.exception.code,"idempotency_payload_conflict")

    def test_second_key_cannot_silently_rewrite_answer(self):
        self.record("NO",key="answer-first-one")
        with self.assertRaises(DomainError) as ctx:
            self.e.record(self.p,self.sid,question_id="synthetic:prior-treatment",
                          value="YES",source="CLIENT",operation_key="answer-second-one")
        self.assertEqual(ctx.exception.status,409)
        self.assertEqual(self.e.profile_snapshot(self.p,self.sid)["answer_ids"].__len__(),1)

    def test_wrong_question_order_denied(self):
        with self.assertRaises(DomainError) as ctx:
            self.e.record(self.p,self.sid,question_id="synthetic:maintenance",
                          value="LOW",source="CLIENT",operation_key="answer-out-of-order")
        self.assertEqual(ctx.exception.code,"question_sequence_or_safety_block")

    def test_invalid_value_and_source_denied(self):
        q=self.question()
        for value,source in (("diagnose-me","CLIENT"),("NO","SYSTEM"),(None,"CLIENT"),("no","CLIENT")):
            with self.subTest(value=value,source=source),self.assertRaises(DomainError):
                self.e.record(self.p,self.sid,question_id=q["question_id"],
                              value=value,source=source,operation_key="bad-value-01")

    def test_revoked_or_cross_tenant_identity_denied(self):
        with self.assertRaises(DomainError):
            self.e.next(Principal("another-specialist",ISS),self.sid)
        with self.assertRaises(DomainError):
            self.e.next(self.p,str(uuid.uuid4()))
        with self.assertRaises(DomainError):
            self.e.next(None,self.sid)

    def test_no_real_service_or_paused_session_allowed(self):
        self.scope.service="actual-hair-color"
        with self.assertRaises(DomainError):
            self.e.next(self.p,self.sid)
        self.scope.service=SYNTHETIC_SERVICE
        self.scope.state="PAUSED"
        with self.assertRaises(DomainError):
            self.e.next(self.p,self.sid)

    def test_restart_persists_order_and_same_receipt(self):
        q=self.question()
        a=self.e.record(self.p,self.sid,question_id=q["question_id"],value="NO",
                        source="SPECIALIST",operation_key="durable-record1")
        second=ConsultationEngine(self.path,self.scope)
        self.assertEqual(second.next(self.p,self.sid)["next_question"]["question_id"],"synthetic:sensitivity")
        b=second.record(self.p,self.sid,question_id=q["question_id"],value="NO",
                        source="SPECIALIST",operation_key="durable-record1")
        self.assertEqual(a,b)

    def test_concurrent_same_command_writes_one_receipt(self):
        q=self.question()
        def call(_):
            return self.e.record(self.p,self.sid,question_id=q["question_id"],value="NO",
                       source="CLIENT",operation_key="race-key-123")
        with ThreadPoolExecutor(max_workers=4) as exe:
            rows=list(exe.map(call,range(4)))
        self.assertTrue(all(x==rows[0] for x in rows))
        self.assertEqual(len(self.e.profile_snapshot(self.p,self.sid)["answer_ids"]),1)

    def test_no_real_client_question_profile_allowed(self):
        cfg=json.loads(FIXTURE_PATH.read_text())
        cfg["profiles"][0]["enabled_for_real_clients"]=True
        with self.assertRaises(ValueError):
            ConsultationEngine(self.path,self.scope,cfg)

    def test_duplicate_or_malformed_question_registry_rejected(self):
        cfg=json.loads(FIXTURE_PATH.read_text())
        cfg["profiles"][0]["questions"].append(dict(cfg["profiles"][0]["questions"][0]))
        with self.assertRaises(ValueError):
            ConsultationEngine(self.path,self.scope,cfg)
        cfg=json.loads(FIXTURE_PATH.read_text())
        cfg["profiles"][0]["questions"][0]["priority"]=True
        with self.assertRaises(ValueError):
            ConsultationEngine(self.path,self.scope,cfg)

    def test_critical_questions_precede_even_higher_ranked_optional_questions(self):
        cfg=json.loads(FIXTURE_PATH.read_text())
        for q in cfg["profiles"][0]["questions"]:
            q["priority"]=1 if q["critical"] else 100
        self.e=ConsultationEngine(self.path,self.scope,cfg)
        self.assertTrue(self.question()["question_id"] in {
            "synthetic:prior-treatment","synthetic:sensitivity"})
        self.record("NO")
        self.assertTrue(self.question()["question_id"] in {
            "synthetic:prior-treatment","synthetic:sensitivity"})
        with self.assertRaises(DomainError) as blocked:
            self.e.record(self.p,self.sid,question_id="synthetic:maintenance",
                          value="LOW",source="CLIENT",operation_key="early-upkeep")
        self.assertEqual(blocked.exception.code,"question_sequence_or_safety_block")

    def test_required_safety_fields_cannot_be_removed_or_downgraded(self):
        for rule in ("missing","downgraded","unknown-not-an-option"):
            with self.subTest(rule=rule),self.assertRaises(ValueError):
                cfg=json.loads(FIXTURE_PATH.read_text())
                qs=cfg["profiles"][0]["questions"]
                if rule=="missing":
                    del qs[1]
                elif rule=="downgraded":
                    qs[1]["critical"]=False
                else:
                    qs[1]["allowed_values"].remove("UNKNOWN")
                ConsultationEngine(self.path,self.scope,cfg)

    def test_unclear_goal_stops_optional_question_and_exact_replay_stays_inert(self):
        for answer in ("NO","NO","UNSURE"):
            receipt=self.record(answer,key="durable-"+answer+"-"+self.question()["question_id"])
        resumed=ConsultationEngine(self.path,self.scope)
        progress=resumed.next(self.p,self.sid)
        self.assertEqual(progress["stop_reason"],"GOAL_CLARIFICATION_REQUIRED")
        self.assertEqual(progress["readiness"],"PROFESSIONAL_CHECK_REQUIRED")
        self.assertIsNone(progress["next_question"])
        self.assertEqual(progress["critical_unknown_keys"],[])
        self.assertEqual(resumed.record(self.p,self.sid,question_id="synthetic:desired-goal",
            value="UNSURE",source="CLIENT",operation_key="durable-UNSURE-synthetic:desired-goal"),receipt)
        with self.assertRaises(DomainError) as blocked:
            resumed.record(self.p,self.sid,question_id="synthetic:maintenance",value="LOW",
                          source="SPECIALIST",operation_key="after-unclear-goal")
        self.assertEqual(blocked.exception.code,"question_sequence_or_safety_block")
        self.assertEqual(len(resumed.profile_snapshot(self.p,self.sid)["answer_ids"]),3)

    def test_snapshot_uses_same_answer_set_for_status_and_receipts(self):
        from unittest.mock import patch
        self.record("NO")
        self.record("YES")
        with patch.object(self.e,"_read_answers",wraps=self.e._read_answers) as read:
            report=self.e.profile_snapshot(self.p,self.sid)
        self.assertEqual(read.call_count,1)
        self.assertEqual(report["readiness"],"PROFESSIONAL_CHECK_REQUIRED")
        self.assertEqual(len(report["answer_ids"]),2)
        self.assertEqual(report["critical_unknown_keys"],["sensitivity_flag"])

    def test_golden_matrix_safety_and_goal_branches_without_duplicate_questions(self):
        for prior in ("YES","NO","UNKNOWN"):
            for sensitivity in ("YES","NO","UNKNOWN"):
                for goal in ("SUBTLE","BOLD","UNSURE"):
                    with self.subTest(prior=prior,sensitivity=sensitivity,goal=goal):
                        scope=ScopeStore()
                        engine=ConsultationEngine(self.path,scope)
                        asked=[]
                        choices={"synthetic:prior-treatment":prior,
                                 "synthetic:sensitivity":sensitivity,
                                 "synthetic:desired-goal":goal,
                                 "synthetic:maintenance":"LOW"}
                        while (result:=engine.next(scope.principal,scope.sid))["next_question"]:
                            q=result["next_question"]["question_id"]
                            self.assertNotIn(q,asked)
                            asked.append(q)
                            engine.record(scope.principal,scope.sid,question_id=q,value=choices[q],
                                          source="CLIENT",operation_key="golden-"+q)
                        length=1 if prior=="UNKNOWN" else (
                               2 if sensitivity in ("YES","UNKNOWN") else (3 if goal=="UNSURE" else 4))
                        self.assertEqual(asked,list(choices)[:length])
                        expected={1:"SPECIALIST_REVIEW_REQUIRED",2:"SPECIALIST_REVIEW_REQUIRED",
                                  3:"GOAL_CLARIFICATION_REQUIRED",4:"SYNTHETIC_QUESTION_BUDGET_COMPLETE"}
                        self.assertEqual(result["stop_reason"],expected[length])

    def test_goal_clarification_is_single_audited_intent_under_concurrent_replay(self):
        from contextlib import closing
        from abc_foundation.eng14_policy import SyntheticQuestionPolicy
        for value in ("NO","NO","UNSURE"):
            self.record(value)
        origin=self.e.next(self.p,self.sid)["goal_clarification"]["original_answer_id"]
        policy=SyntheticQuestionPolicy()

        def authority(_,sid,version):
            return dict(self.scope.get(self.p,sid),state_version=version)

        spec={"goal_answer_id":origin,"value":"BOLD","reason":"PREFERENCE_CLARIFIED_BY_SPECIALIST",
              "operation_key":"clarify-parallel","expected_version":0,
              "authorize_version":authority,"question_policy":policy}

        with ThreadPoolExecutor(max_workers=4) as pool:
            receipts=list(pool.map(lambda _:self.e.clarify_goal(self.p,self.sid,**spec),range(4)))
        self.assertTrue(all(receipt==receipts[0] for receipt in receipts))
        resumed=ConsultationEngine(self.path,self.scope)
        self.assertEqual(resumed.next(self.p,self.sid)["next_question"]["question_id"],"synthetic:maintenance")
        for changed,code in (({"value":"SUBTLE"},"idempotency_payload_conflict"),
                             ({"operation_key":"clarify-again"},"goal_clarification_not_allowed")):
            with self.subTest(changed=changed),self.assertRaises(DomainError) as denied:
                resumed.clarify_goal(self.p,self.sid,**(spec|changed))
            self.assertEqual(denied.exception.code,code)
        with closing(self.e._connect()) as con:
            self.assertEqual(con.execute("""SELECT value FROM eng02_answers
                WHERE answer_id=?""",(origin,)).fetchone()[0],"UNSURE")
            records=con.execute("""SELECT goal_answer_id,actor_id,actor_issuer,
                policy_decision_id,session_version FROM eng02_goal_clarifications""").fetchall()
        self.assertEqual(len(records),1)
        record=records[0]
        self.assertEqual(tuple(record)[:3],(origin,self.p.subject,self.p.issuer))
        uuid.UUID(record["policy_decision_id"])
        self.assertEqual(record["session_version"],0)

    def test_flagged_or_incomplete_safety_never_allows_clarification(self):
        from abc_foundation.eng14_policy import SyntheticQuestionPolicy
        policy=SyntheticQuestionPolicy()
        ctx={"command_id":"test-goal-clarification","tenant_id":"fixture",
             "session_id":self.sid,"service_id":SYNTHETIC_SERVICE,
             "state":"CREATED","profile_version":"synthetic-1.0.0"}
        for snapshot in ({}, {"synthetic:sensitivity":"YES"},
                         {"synthetic:sensitivity":"UNKNOWN"},
                         {"synthetic:sensitivity":"NO","synthetic:prior-treatment":"UNKNOWN"}):
            with self.subTest(snapshot=snapshot),self.assertRaises(DomainError):
                policy.require_allow(policy.evaluate_goal_clarification(
                    **ctx,answers={"synthetic:desired-goal":"UNSURE",**snapshot}))
        self.record("NO")
        self.record("YES")
        self.assertNotIn("goal_clarification",self.e.next(self.p,self.sid))
        with self.assertRaises(DomainError) as denied:
            self.e.clarify_goal(self.p,self.sid,goal_answer_id=str(uuid.uuid4()),value="BOLD",
                reason="GOAL_CONFIRMED_IN_CONSULTATION",operation_key="not-a-bypass",expected_version=0,
                authorize_version=lambda _,sid,v:dict(self.scope.get(self.p,sid),state_version=v),
                question_policy=policy)
        self.assertEqual(denied.exception.code,"goal_clarification_not_allowed")
