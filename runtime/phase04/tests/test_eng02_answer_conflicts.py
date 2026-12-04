"""Fictional consultation acceptance cases for contradiction and specialist review."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from tempfile import TemporaryDirectory
import unittest

from abc_foundation.eng02_consultation import ConsultationEngine
from abc_foundation.eng14_policy import SyntheticQuestionPolicy
from abc_foundation.store import DomainError
from test_eng02_consultation import ScopeStore


class AnswerConflictTests(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.scope=ScopeStore()
        self.engine=ConsultationEngine(folder.name+"/preview.sqlite",self.scope)
        self.actor=self.scope.principal
        self.sid=self.scope.sid

    def progress(self, engine=None):
        return (engine or self.engine).next(self.actor,self.sid,include_review=True)

    def answer(self,value):
        row=self.progress()["next_question"]
        return self.engine.record(self.actor,self.sid,question_id=row["question_id"],value=value,
                                  source="CLIENT",operation_key="answer-"+row["question_id"])

    def authority(self,_,sid,version):
        if version!=0:
            raise DomainError(409,"state_version_conflict")
        return dict(self.scope.get(self.actor,sid),state_version=version)

    def mutate(self,op,body,key,version=0,engine=None):
        return (engine or self.engine).review_answer(
            self.actor,self.sid,operation=op,body=body,operation_key=key,
            expected_version=version,authorize_version=self.authority,question_policy=SyntheticQuestionPolicy())

    def report(self,old,new="YES",key="report-one"):
        return self.mutate("report",{"answer_id":old["answer_id"],"submitted_value":new},key)

    def test_critical_conflict_survives_restart_blocks_advice_and_cannot_be_overridden(self):
        self.answer("NO")
        sensitivity=self.answer("NO")
        receipt=self.report(sensitivity)
        reopened=ConsultationEngine(self.engine.path,self.scope)
        progress=self.progress(reopened)
        self.assertEqual(progress["readiness"],"PROFESSIONAL_CHECK_REQUIRED")
        self.assertEqual(progress["stop_reason"],"ANSWER_CONFLICT_REVIEW_REQUIRED")
        self.assertIsNone(progress["next_question"])
        self.assertNotIn("goal_clarification",progress)
        c=progress["answer_review"]["cases"][0]
        self.assertEqual((c["previous_value"],c["submitted_value"]),("NO","YES"))
        self.assertEqual(c["allowed_choices"],[])
        for choice in ("KEEP_PREVIOUS","USE_SUBMITTED"):
            with self.subTest(choice=choice),self.assertRaises(DomainError) as refused:
                self.mutate("resolve",{"conflict_id":receipt["conflict_id"],"choice":choice},"not-a-bypass",
                            engine=reopened)
            self.assertEqual(refused.exception.code,"answer_resolution_not_allowed")
        with self.assertRaises(DomainError):
            self.engine.record(self.actor,self.sid,question_id="synthetic:desired-goal",
                               value="SUBTLE",source="SPECIALIST",operation_key="try-continue")
        with closing(reopened._connect()) as con:
            self.assertEqual(con.execute("SELECT value FROM eng02_answers WHERE answer_id=?",
                                         (sensitivity["answer_id"],)).fetchone()[0],"NO")
            self.assertEqual(con.execute("SELECT count(*) FROM eng02_conflict_resolutions").fetchone()[0],0)

    def test_preference_only_review_returns_to_next_applicable_question(self):
        self.answer("NO")
        self.answer("NO")
        goal=self.answer("SUBTLE")
        reported=self.report(goal,"BOLD")
        self.assertIsNone(self.progress()["next_question"])
        body={"conflict_id":reported["conflict_id"],"choice":"USE_SUBMITTED"}
        first=self.mutate("resolve",body,"finish-review")
        self.assertEqual(self.mutate("resolve",body,"finish-review"),first)
        with self.assertRaises(DomainError) as denied:
            self.mutate("resolve",{**body,"choice":"KEEP_PREVIOUS"},"finish-review")
        self.assertEqual(denied.exception.code,"idempotency_payload_conflict")
        self.assertEqual(self.progress()["next_question"]["question_id"],"synthetic:maintenance")
        self.answer("LOW")
        self.assertEqual(self.progress()["readiness"],"READY_FOR_RECOMMENDATION")
        with closing(self.engine._connect()) as con:
            original=con.execute("SELECT value FROM eng02_answers WHERE answer_id=?",
                                 (goal["answer_id"],)).fetchone()[0]
            self.assertEqual(original,"SUBTLE")
            self.assertEqual(con.execute("SELECT selected_value FROM eng02_conflict_resolutions").fetchone()[0],"BOLD")

    def test_report_validates_target_and_replays_concurrent_copies_once(self):
        old=self.answer("NO")
        for variant in ({"answer_id":"00000000-0000-0000-0000-000000000000","submitted_value":"YES"},
                        {"answer_id":old["answer_id"],"submitted_value":"NO"},
                        {"answer_id":old["answer_id"],"submitted_value":"FREE_TEXT"}):
            with self.subTest(variant=variant),self.assertRaises(DomainError):
                self.mutate("report",variant,"invalid-variant")
        with self.assertRaises(DomainError) as stale:
            self.mutate("report",{"answer_id":old["answer_id"],"submitted_value":"YES"},"stale-review",1)
        self.assertEqual(stale.exception.code,"state_version_conflict")
        with ThreadPoolExecutor(max_workers=4) as pool:
            receipts=list(pool.map(lambda _:self.report(old),range(4)))
        self.assertTrue(all(x==receipts[0] for x in receipts))
        self.assertEqual(len(self.progress()["answer_review"]["cases"]),1)

    def test_review_cannot_enter_unclear_goal_override(self):
        self.answer("NO")
        self.answer("NO")
        record=self.answer("UNSURE")
        receipt=self.report(record,"SUBTLE")
        self.assertEqual(self.progress()["answer_review"]["cases"][0]["allowed_choices"],[])
        with self.assertRaises(DomainError) as denied:
            self.mutate("resolve",{"conflict_id":receipt["conflict_id"],"choice":"USE_SUBMITTED"},"try-clear-unsure")
        self.assertEqual(denied.exception.code,"answer_resolution_not_allowed")
