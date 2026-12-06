from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.client import HTTPConnection
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from experiments.phase10_salon.product_acceptance import FixtureProduct, STEPS
from experiments.phase10_salon.scheduling import Denied
from experiments.phase10_salon.serve_product_acceptance import COOKIE, PREFIX, fixture_server

ORIGIN = "LOCAL_INTEGRATION_ONLY"


@contextmanager
def serving():
    with patch.dict(os.environ, {"ABC_ENV":ORIGIN}), fixture_server() as app:
        thread = Thread(target=app.serve_forever, daemon=True)
        thread.start()
        try:
            yield app
        finally:
            app.shutdown()
            thread.join(timeout=10)


class TestProductAccept(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = FixtureProduct(Path(folder.name) / "fixture.db")

    def test_entire_flow_and_idempotent_receipts(self):
        for rev, step in enumerate(STEPS):
            result = self.app.act(step, rev)
            self.assertEqual(result, self.app.act(step, rev))
            self.assertEqual(result["revision"], rev + 1)
            if step == "reserve":
                self.assertEqual(result["stock"], {"on_hand":5,"reserved":4,"available":1})
            elif step == "consume":
                self.assertEqual(result["stock"], {"on_hand":1,"reserved":0,"available":1})
            elif step == "invoice":
                self.assertEqual(result["invoice"], {"count":1,"journal_net_minor":12000})
        self.assertEqual(result["stock"], {"on_hand":4,"reserved":0,"available":4})
        self.assertEqual(result["reconciliation"]["status"], "RECONCILED_FIXTURE_ONLY")
        self.assertFalse(result["reconciliation"]["real_settlement"])
        self.assertEqual(result["reconciliation"]["net_minor"], 0)
        self.assertFalse(result["external_effect"])
        self.assertFalse(result["phase10_release_approved"])
        self.assertTrue(all(not self.app.search(key)["results"] for key in result["studio_ids"]))

    def test_out_of_order_unknown_and_invalid_revisions_do_not_advance(self):
        for args, error in (((["book"], 0), "FIXTURE_ACTION_INVALID"),
                            (("book", True), "FIXTURE_ACTION_INVALID"),
                            (("invoice", 0), "FIXTURE_STEP_NOT_CURRENT"),
                            (("book", 2), "FIXTURE_STEP_NOT_CURRENT")):
            with self.subTest(args=args), self.assertRaisesRegex(Denied, error):
                self.app.act(*args)
        self.assertEqual(self.app.state()["revision"], 0)

    def test_concurrent_same_step_creates_one_receipt(self):
        with ThreadPoolExecutor(4) as pool:
            replies = list(pool.map(lambda _: self.app.act("book", 0), range(6)))
        self.assertTrue(all(r == replies[0] for r in replies))
        self.assertEqual(len(self.app.state()["completed"]), 1)


class TestLocalTransport(unittest.TestCase):
    def call(self, server, method="GET", path="/", *, cookie=None, body=None, origin=None, host=None):
        con = HTTPConnection("127.0.0.1", server.server_port, timeout=8)
        headers = {}
        if cookie:
            headers["Cookie"] = cookie
        if origin:
            headers["Origin"] = origin
        if host:
            headers["Host"] = host
        if body is not None:
            headers["Content-Type"] = "application/json"
        try:
            con.request(method, path, body=body, headers=headers)
            r = con.getresponse()
            return r.status, dict(r.getheaders()), r.read()
        finally:
            con.close()

    def session(self, app):
        status, headers, body = self.call(app)
        self.assertEqual(status, 200)
        self.assertIn(b"local-operations.js", body)
        self.assertIn(b"connect-src 'self'", body)
        value = headers["Set-Cookie"]
        self.assertTrue(value.startswith(COOKIE+"="))
        self.assertIn("HttpOnly", value)
        self.assertIn("SameSite=Strict", value)
        return value.split(";")[0]

    def test_server_refuses_mode_other_than_local(self):
        with patch.dict(os.environ, {"ABC_ENV":"PRODUCTION"}), self.assertRaisesRegex(
            RuntimeError, "LOCAL_INTEGRATION_ONLY_REQUIRED"
        ):
            with fixture_server():
                self.fail("server should not exist")

    def test_cookie_scope_two_browsers_have_separate_receipts(self):
        with serving() as app:
            self.assertEqual(app.server_address[0], "127.0.0.1")
            first, second = self.session(app), self.session(app)
            self.assertNotEqual(first, second)
            path = PREFIX+"/actions"
            request = b'{"action":"book","revision":0}'
            r = self.call(app, "POST", path, cookie=first, body=request, origin=app.origin)
            self.assertEqual(r[0], 200)
            self.assertEqual(json.loads(r[2])["revision"], 1)
            second_state = self.call(app, path=PREFIX+"/state", cookie=second)
            self.assertEqual(json.loads(second_state[2])["revision"], 0)
            self.assertEqual(self.call(app,path=PREFIX+"/state")[0], 401)
            self.assertNotIn(b"fixture:c1", r[2])

    def test_requests_without_local_origin_or_cookie_are_denied(self):
        with serving() as app:
            cookie = self.session(app)
            path = PREFIX+"/actions"
            body = b'{"action":"book","revision":0}'
            self.assertEqual(self.call(app,"POST",path,body=body,cookie=cookie)[0],403)
            self.assertEqual(self.call(app,"POST",path,body=body,cookie=cookie,origin="https://example.invalid")[0],403)
            self.assertEqual(self.call(app,path=PREFIX+"/state",cookie=cookie,host="example.invalid")[0],403)
            self.assertEqual(self.call(app,"POST",path,body=body,origin=app.origin)[0],401)
            self.assertEqual(json.loads(self.call(app,path=PREFIX+"/state",cookie=cookie)[2])["revision"],0)

    def test_api_accepts_only_typed_actions_and_keeps_outbound_routes_absent(self):
        with serving() as app:
            cookie = self.session(app)
            for body, expected in ((b'{"action":"book","action":"invoice","revision":0}',400),
                                   (b'{"action":"book","revision":0,"customer":"extra"}',400),
                                   (b'{"action":"invoice","revision":0}',409),
                                   (b'{"action":"charge","revision":0}',422),
                                   (b" "*600,413)):
                r = self.call(app,"POST",PREFIX+"/actions",body=body,cookie=cookie,origin=app.origin)
                self.assertEqual(r[0],expected)
            self.assertEqual(self.call(app,path=PREFIX+"/payments",cookie=cookie)[0],404)
            self.assertEqual(json.loads(self.call(app,path=PREFIX+"/state",cookie=cookie)[2])["revision"],0)
