"""Exercise the existing consultation gates, not just the synthetic lab's check."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import unittest
from uuid import uuid4

import psycopg

from abc_foundation.consent_lab import ConsentLab
from abc_foundation.store import DomainError
import test_synthetic_consent_lab as synthetic


@unittest.skipUnless(os.getenv("ABC_TEST_PG_ADMIN_DSN"),"disposable PostgreSQL required")
class CanonicalConsentPreview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        synthetic.SyntheticConsentLab.setUpClass.__func__(cls)

    actor=synthetic.SyntheticConsentLab.actor
    make=synthetic.SyntheticConsentLab.make
    modify=synthetic.SyntheticConsentLab.modify
    bearer=synthetic.SyntheticConsentLab.bearer
    consult=synthetic.SyntheticConsentLab.consult
    booked=synthetic.SyntheticConsentLab.booked
    cmd=synthetic.SyntheticConsentLab.cmd
    store=staticmethod(synthetic.SyntheticConsentLab.store)
    server=synthetic.SyntheticConsentLab.server
    http=synthetic.SyntheticConsentLab.http

    def setUp(self):
        synthetic.SyntheticConsentLab.setUp(self)
        self.modify("UPDATE abc_consent_lab.bindings SET canonical_candidate=true WHERE session_id IN (%s,%s)",
                    (self.sid,self.second))
        self.modify("UPDATE abc.memberships SET verified_qualification=true WHERE subject=%s",(self.staff,))
        self.lab=ConsentLab(self.lab_dsn,canonical=True)

    def preflight(self, *, synthetic_preview=True, sid=None):
        return self.store().authorize_capture_preflight(self.actor(self.staff),sid or self.sid,0,
                                                         synthetic_preview=synthetic_preview)

    def allowed(self, p, *, sid=None, synthetic_preview=True):
        return self.store().has_verified_consent(self.actor(self.staff),sid or self.sid,p,
                                                 synthetic_preview=synthetic_preview)

    def choice(self,p,actor=None):
        ref=str(uuid4())
        self.cmd("ack",actor or self.client,purpose=p,ref=ref)
        return ref

    def approve(self,p,ref):
        return self.cmd("approve",self.reviewer,purpose=p,ref=ref)

    def ledger(self):
        with psycopg.connect(self.admin) as con:
            return con.execute("""SELECT consent_id,purpose,status,revoked_at IS NOT NULL,synthetic_salon_sample
                        FROM abc.consent_evidence WHERE session_id=%s ORDER BY purpose""",(self.sid,)).fetchall()

    def no_media(self):
        with psycopg.connect(self.admin) as con:
            self.assertEqual(con.execute("SELECT state,state_version FROM abc.sessions WHERE session_id=%s",
                            (self.sid,)).fetchone(),("CREATED",0))
            self.assertEqual(con.execute("SELECT count(*) FROM abc.outbox WHERE aggregate_id=%s",
                            (self.sid,)).fetchone()[0],1)

    def denied(self):
        with self.assertRaisesRegex(DomainError,"pre_capture_consent_or_session_denied"): self.preflight()

    def test_existing_consultation_api_uses_two_distinct_receipts_and_never_accepts_media(self):
        cap=self.choice("CAPTURE")
        self.assertEqual(self.ledger()[0][2:],("PENDING_VERIFICATION",False,True))
        self.denied()
        self.assertFalse(self.allowed("CAPTURE"))
        self.approve("CAPTURE",cap)
        self.assertTrue(self.allowed("CAPTURE"))
        self.assertFalse(self.allowed("AI_PROCESSING"))
        self.assertFalse(self.allowed("CAPTURE",sid=self.second))
        self.assertFalse(self.allowed("CAPTURE",synthetic_preview=False))
        self.denied()
        ai=self.choice("AI_PROCESSING")
        self.denied()
        self.approve("AI_PROCESSING",ai)
        self.assertEqual({(r[1][0],r[2]) for r in self.ledger()},
                         {("CAPTURE","ACTIVE"),("AI_PROCESSING","ACTIVE")})
        boundary=self.preflight()
        self.assertTrue(boundary["consent_checked"])
        self.assertFalse(boundary["capture_authorized"])
        self.assertFalse(boundary["customer_media_accepted"])
        with self.assertRaisesRegex(DomainError,"pre_capture_consent_or_session_denied"):
            self.preflight(synthetic_preview=False)
        with self.server() as port:
            path="/v1/consultations/"+self.sid
            self.assertEqual(self.http(port,path+"/media",{},self.staff)[0],501)
            self.assertEqual(self.http(port,path+"/consents",{},self.staff)[0],501)
            body={"session_id":self.sid,"purpose":"AI_PROCESSING"}
            code,response=self.http(port,"/_calendar/v1/consent-check",body,self.staff)
            self.assertEqual(code,200)
            self.assertFalse(json.loads(response)["execution_authorized"])
            self.cmd("withdraw",self.client,ref=cap)
            self.assertEqual(self.http(port,path+"/media",{},self.staff)[0],403)
            self.assertEqual(self.http(port,"/_calendar/v1/consent-check",body,self.staff)[0],200)
        self.assertFalse(self.allowed("CAPTURE"))
        self.assertTrue(self.allowed("AI_PROCESSING"))
        self.assertEqual(next(x for x in self.ledger() if x[1]==["CAPTURE"])[2:4],("WITHDRAWN",True))
        self.no_media()

    def test_legacy_bundle_conflicts_without_partial_acknowledgment(self):
        with psycopg.connect(self.admin) as con:
            cid=uuid4()
            con.execute("""INSERT INTO abc.consent_evidence (consent_id,tenant_id,branch_id,session_id,client_id,
                  status,purpose,evidence_digest,disclosure_version,retention_policy_id)
                VALUES(%s,%s,%s,%s,%s,'PENDING_VERIFICATION',ARRAY['CAPTURE','AI_PROCESSING'],
                  'legacy-test-proof','legacy-v1','integration-only')""",
                (cid,self.tenant,self.branch,self.sid,self.customer))
        with self.assertRaisesRegex(DomainError,"consent_lab_conflict"): self.choice("CAPTURE")
        self.assertEqual(self.cmd("status",self.client)["status"],"MISSING")
        self.modify("UPDATE abc.consent_evidence SET status='EXPIRED' WHERE consent_id=%s",(cid,))
        self.choice("CAPTURE")
        with psycopg.connect(self.admin) as con, self.assertRaises(psycopg.errors.ExclusionViolation):
            con.execute("""INSERT INTO abc.consent_evidence (consent_id,tenant_id,branch_id,session_id,client_id,
                  status,purpose,evidence_digest,disclosure_version,retention_policy_id)
                VALUES(%s,%s,%s,%s,%s,'PENDING_VERIFICATION',ARRAY['PREVIEW_STORAGE'],
                  'legacy-test-proof','legacy-v1','integration-only')""",
                (uuid4(),self.tenant,self.branch,self.sid,self.customer))

    def test_expired_and_disabled_receipts_do_not_qualify(self):
        cap=self.choice("CAPTURE")
        ai=self.choice("AI_PROCESSING")
        self.approve("CAPTURE",cap)
        self.approve("AI_PROCESSING",ai)
        self.assertTrue(self.preflight()["consent_checked"])
        # Simulate elapsed time in this disposable DB; the application roles
        # are not granted these privileges and cannot change this deadline.
        with psycopg.connect(self.admin) as con:
            con.execute("ALTER TABLE abc.consent_evidence DISABLE TRIGGER trg_guard_consent")
            con.execute("UPDATE abc.consent_evidence SET valid_until=now()-interval '1 second' WHERE consent_id=%s",(ai,))
            con.execute("ALTER TABLE abc.consent_evidence ENABLE TRIGGER trg_guard_consent")
        self.assertFalse(self.allowed("AI_PROCESSING"))
        self.assertTrue(self.allowed("CAPTURE"))
        self.denied()
        self.modify("UPDATE abc_consent_lab.bindings SET enabled=false WHERE session_id=%s",(self.sid,))
        self.assertFalse(self.allowed("CAPTURE"))

    def test_restricted_and_concurrent_projection_is_atomic(self):
        for role,dsn in (("abc_consent_lab_runtime",self.lab_dsn),("abc_app",os.environ["ABC_TEST_PG_DSN"])):
            with psycopg.connect(dsn) as con:
                self.assertFalse(con.execute("SELECT pg_has_role(%s,'abc_salon_consent_projector','MEMBER')",(role,)).fetchone()[0])
                with self.assertRaises(psycopg.errors.InsufficientPrivilege),con.transaction():
                    con.execute("UPDATE abc.consent_evidence SET status='ACTIVE' WHERE session_id=%s",(self.sid,))
        self.lab=ConsentLab(self.lab_dsn)
        with self.assertRaisesRegex(DomainError,"consent_lab_denied"):self.choice("CAPTURE")
        self.assertEqual(self.ledger(),[])
        self.lab=ConsentLab(self.lab_dsn,canonical=True)
        ref=str(uuid4())
        with ThreadPoolExecutor(5) as pool:
            receipts=list(pool.map(lambda _:self.cmd("ack",self.client,ref=ref),range(8)))
        self.assertEqual(receipts,[receipts[0]]*8)
        self.assertEqual(len(self.ledger()),1)
        self.cmd("reject",self.reviewer,ref=ref)
        self.assertEqual(self.ledger()[0][2],"WITHDRAWN")
        new=self.choice("CAPTURE")
        with self.assertRaisesRegex(DomainError,"consent_lab_conflict"): self.approve("CAPTURE",ref)
        self.approve("CAPTURE",new)
        self.assertTrue(self.allowed("CAPTURE"))

    @unittest.skipUnless(os.getenv("ABC_CALENDAR_BROWSER"),"set Chromium")
    def test_browser_crosses_the_canonical_gate_with_independent_revocation(self):
        from playwright.sync_api import expect, sync_playwright
        with self.server() as port,sync_playwright() as p:
            origin=f"http://127.0.0.1:{port}"
            b=p.chromium.launch(executable_path=os.environ["ABC_CALENDAR_BROWSER"],args=["--no-sandbox"])
            def card(page,p="CAPTURE"):
                return page.locator(f'[data-purpose="{p}"]')
            def refresh(page,sid=None):
                if sid: page.locator("#session").fill(sid)
                page.locator("#open button").click()
                expect(page.locator("#status")).to_have_text("وضعیت خوانده شد.")
            def open_page(who):
                ctx=b.new_context(viewport={"width":390,"height":844},extra_http_headers={"Authorization":self.bearer(who)})
                page=ctx.new_page();page.goto(origin+"/workspace/consent-lab.html")
                refresh(page,self.sid)
                return page
            client,reviewer,staff=(open_page(x) for x in (self.client,self.reviewer,self.staff))
            def check(purpose,message):
                card(staff,purpose).get_by_role("button",name="بررسی اعتبار").click()
                expect(staff.locator("#status")).to_contain_text(message)
            def media_status():
                return staff.evaluate("""sid=>fetch('/v1/consultations/'+sid+'/media',{
                  method:'POST',headers:{'Content-Type':'application/json','X-Expected-State-Version':'0'},
                  body:'{}'
                }).then(r=>r.status)""",self.sid)
            for purpose in ("CAPTURE","AI_PROCESSING"):
                card(client,purpose).get_by_role("checkbox").check()
                card(client,purpose).get_by_role("button",name="ثبت انتخاب").click()
                expect(card(client,purpose).locator("[data-status]")).to_have_attribute("data-status","PENDING_VERIFICATION")
                check(purpose,"معتبر نیست")
                self.assertEqual(media_status(),403)
                refresh(reviewer)
                card(reviewer,purpose).get_by_role("button",name="تأیید شاهد").click()
                expect(card(reviewer,purpose).locator("[data-status]")).to_have_attribute("data-status","ACTIVE")
                check(purpose,"شاهد معتبر آزمایشی است")
            self.assertEqual(media_status(),501)
            refresh(client)
            card(client).get_by_role("button",name="لغو همین مجوز").click()
            expect(card(client).locator("[data-status]")).to_have_attribute("data-status","WITHDRAWN")
            check("CAPTURE","معتبر نیست")
            check("AI_PROCESSING","شاهد معتبر آزمایشی است")
            self.assertEqual(media_status(),403)
            refresh(staff,self.second)
            check("AI_PROCESSING","معتبر نیست")
            self.no_media()
            b.close()
