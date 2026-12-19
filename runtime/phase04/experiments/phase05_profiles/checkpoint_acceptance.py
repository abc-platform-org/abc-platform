"""Disposable, local acceptance harness for the exact haircut planning graph.

This is not loaded by the browser, authenticated runtime, or staging. The grant
is a test fixture, not real consent or an authorization adapter.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import uuid

from .build_pilot_preview import build_graph

MODULE = "experiments.phase05_profiles.checkpoint_acceptance"
SCOPE = "SYNTHETIC_REVIEW_ONLY"
OPERATIONS = {"new", "answer", "pause", "resume", "withdraw"}


class Denied(ValueError):
    pass


def packed(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


class LocalPilot:
    """SQLite transaction boundary around a real PQ-06 graph, fixture authority only."""

    def __init__(self, path):
        self.path = Path(path)
        if (os.getenv("ABC_ENV") != "LOCAL_INTEGRATION_ONLY"
                or self.path.name != "fixture.sqlite"
                or not self.path.parent.name.startswith("abc-haircut-resume-")):
            raise RuntimeError("disposable local haircut fixture required")
        self.graph = build_graph()
        with closing(self.connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS state(
                  id TEXT PRIMARY KEY, rev INTEGER NOT NULL, phase TEXT NOT NULL,
                  consent TEXT NOT NULL, graph_sha TEXT NOT NULL, node TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS receipt(
                  id TEXT NOT NULL, intent TEXT NOT NULL, request TEXT NOT NULL,
                  result TEXT NOT NULL, PRIMARY KEY(id,intent)
                );
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=4)
        db.row_factory = sqlite3.Row
        return db

    def execute(self, req):
        if not isinstance(req, dict) or req.get("action") not in OPERATIONS:
            raise Denied("unsupported_action")
        action = req["action"]
        if set(req) != ({"action","session","version","intent","field","value"}
                        if action == "answer" else {"action","session","version","intent"}):
            raise Denied("invalid_request_shape")
        sid, version, intent = req["session"], req["version"], req["intent"]
        if (not isinstance(sid,str) or not re.fullmatch(r"[0-9a-f]{32}",sid)
                or type(version) is not int or version < -1
                or not isinstance(intent,str) or not re.fullmatch(r"[a-z0-9-]{1,40}",intent)):
            raise Denied("invalid_request")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return self._mutate(db, req, action, sid, version, intent)

    def _mutate(self, db, req, action, sid, version, intent):
        row = db.execute("SELECT * FROM state WHERE id=?", (sid,)).fetchone()
        if row is None and action != "new":
            raise Denied("unknown_session")
        if row is not None:
            if row["graph_sha"] != self.graph["source_sha256"]:
                raise Denied("profile_revision_changed")
            # Recheck the gate before returning even an idempotent old receipt.
            if row["consent"] != "ACTIVE" and action != "withdraw":
                raise Denied("consent_withdrawn")
        prior = db.execute("SELECT request,result FROM receipt WHERE id=? AND intent=?",
                           (sid,intent)).fetchone()
        if prior:
            if prior["request"] != packed(req):
                raise Denied("intent_payload_changed")
            result = json.loads(prior["result"])
            if row["rev"] != result["revision"]:
                raise Denied("stale_receipt")
            return result
        if action == "new":
            if row is not None or version != -1:
                raise Denied("session_exists_or_wrong_version")
            phase, consent, node = "ACTIVE", "ACTIVE", self.graph["entry"]
            db.execute("INSERT INTO state VALUES(?,?,?,?,?,?)",
                       (sid,0,phase,consent,self.graph["source_sha256"],node))
        else:
            if row["rev"] != version:
                raise Denied("stale_revision")
            phase, consent, node = row["phase"],row["consent"],row["node"]
            current = self.graph["nodes"][node]
            if action == "withdraw":
                phase, consent = "BLOCKED", "WITHDRAWN"
            elif action == "pause" and phase == "ACTIVE":
                phase = "PAUSED"
            elif action == "resume" and phase == "PAUSED":
                phase = "ACTIVE"
            elif action == "answer" and phase == "ACTIVE":
                if (not isinstance(req["value"],str) or req["field"] != current["next"]
                        or req["value"] not in current["answers"]):
                    raise Denied("invalid_answer_or_sequence")
                node = current["answers"][req["value"]]
            else:
                raise Denied("operation_not_allowed_in_state")
            count = db.execute("UPDATE state SET rev=?,phase=?,consent=?,node=? WHERE id=? AND rev=?",
                               (version+1,phase,consent,node,sid,version)).rowcount
            if count != 1:
                raise Denied("stale_revision")
        current = self.graph["nodes"][node]
        result = {"scope":SCOPE,"session":sid,"revision":version+1,"phase":phase,
                  "next":current["next"] if phase=="ACTIVE" else None,
                  "answers":current["history"] if consent=="ACTIVE" else [],
                  "release_allowed":False}
        db.execute("INSERT INTO receipt VALUES(?,?,?,?)",
                   (sid,intent,packed(req),packed(result)))
        return result


def worker(path):
    pilot = LocalPilot(path)
    for line in sys.stdin:
        try:
            print(packed(pilot.execute(json.loads(line))), flush=True)
        except Denied as e:
            print(packed({"error":str(e)}), flush=True)


class HaircutRestart(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory(prefix="abc-haircut-resume-"))
        self.db = Path(folder) / "fixture.sqlite"
        self.sid = uuid.uuid4().hex

    def start(self):
        p = subprocess.Popen([sys.executable,"-m",MODULE,"--worker",str(self.db)],
                             stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        self.addCleanup(self.stop, p)
        return p

    @staticmethod
    def stop(p):
        if p.poll() is None:
            p.kill()
            p.wait(timeout=5)
        p.stdin.close()
        p.stdout.close()

    def send(self,p,action,version,intent,**args):
        p.stdin.write(packed(dict(action=action,session=self.sid,version=version,
                                  intent=intent,**args))+"\n")
        p.stdin.flush()
        return json.loads(p.stdout.readline())

    def paused(self):
        p=self.start()
        self.assertEqual(self.send(p,"new",-1,"start")["next"],"scalp_concern")
        self.assertEqual(self.send(p,"answer",0,"first",field="scalp_concern",
                                   value="NOT_REPORTED")["next"],"observation_review_state")
        self.assertEqual(self.send(p,"answer",1,"second",field="observation_review_state",
                                   value="RECORDED")["next"],"style_budget")
        self.assertIsNone(self.send(p,"pause",2,"pause")["next"])
        return p

    def test_real_process_stop_then_resume_and_idempotent_next_answer(self):
        old=self.paused()
        self.stop(old)  # Force process termination only after durable checkpoint reply.
        p=self.start()
        self.assertNotEqual(p.pid,old.pid)
        resumed=self.send(p,"resume",3,"resume")
        self.assertEqual((resumed["session"],resumed["next"]),(self.sid,"style_budget"))
        self.assertEqual(resumed["answers"],[
            ["scalp_concern","NOT_REPORTED"],["observation_review_state","RECORDED"]])
        self.assertEqual(resumed,self.send(p,"resume",3,"resume"))
        self.assertEqual(self.send(p,"answer",4,"wrong",field="transition",value="VISIBLE"),
                         {"error":"invalid_answer_or_sequence"})
        got=self.send(p,"answer",4,"third",field="style_budget",value="QUICK")
        self.assertEqual(got,self.send(p,"answer",4,"third",field="style_budget",value="QUICK"))
        self.assertEqual(self.send(p,"answer",4,"third",field="style_budget",value="UNKNOWN"),
                         {"error":"intent_payload_changed"})
        self.assertEqual((len(got["answers"]),got["revision"],got["next"]),(3,5,"transition"))
        self.assertFalse(got["release_allowed"])

    def test_withdrawal_during_pause_blocks_next_question_and_write(self):
        old=self.paused()
        self.assertEqual(self.send(old,"withdraw",3,"withdraw")["phase"],"BLOCKED")
        self.stop(old)
        p=self.start()
        self.assertEqual(self.send(p,"resume",3,"resume"),{"error":"consent_withdrawn"})
        self.assertEqual(self.send(p,"answer",4,"third",field="style_budget",value="QUICK"),
                         {"error":"consent_withdrawn"})
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT rev,consent FROM state").fetchone(),(4,"WITHDRAWN"))
            self.assertEqual(db.execute("SELECT count(*) FROM receipt").fetchone()[0],5)

    def test_withdrawal_after_resume_rejects_prior_receipt(self):
        old=self.paused()
        self.assertEqual(self.send(old,"resume",3,"resume")["next"],"style_budget")
        self.assertEqual(self.send(old,"withdraw",4,"withdraw")["phase"],"BLOCKED")
        self.stop(old)
        p=self.start()
        self.assertEqual(self.send(p,"resume",3,"resume"),{"error":"consent_withdrawn"})
        self.assertEqual(self.send(p,"answer",5,"third",field="style_budget",value="QUICK"),
                         {"error":"consent_withdrawn"})

    def test_competing_resumes_only_one_can_advance(self):
        old=self.paused()
        self.stop(old)
        a,b=self.start(),self.start()
        with ThreadPoolExecutor(max_workers=2) as pool:
            x=pool.submit(self.send,a,"resume",3,"intent-a")
            y=pool.submit(self.send,b,"resume",3,"intent-b")
            outcomes=[x.result(timeout=10),y.result(timeout=10)]
        self.assertEqual(sum(r.get("revision")==4 for r in outcomes),1)
        self.assertIn({"error":"stale_revision"},outcomes)


if __name__ == "__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--worker":
        worker(sys.argv[2])
    elif os.getenv("ABC_ENV")=="LOCAL_INTEGRATION_ONLY":
        unittest.main(verbosity=2)
    else:
        raise SystemExit("disposable local integration only")
