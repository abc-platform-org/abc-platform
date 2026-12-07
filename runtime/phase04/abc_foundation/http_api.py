"""Fail-closed HTTP adapter with explicit opt-in calendar routes."""
import json
import re
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .calendar_agenda import PATH as AGENDA_PATH, query_params
from .calendar_clients import CHECK, HISTORY, SEARCH, check as check_client_consent
from .calendar_choices import PATH as CHOICES_PATH, parse as parse_choices
from .auth import AuthError, verify_bearer
from .oidc import IdentityError
from .store import DomainError

APPOINTMENT_RE = re.compile(r"^/v1/appointments/([a-f0-9-]{36})$")
MOVE_APPOINTMENT_RE = re.compile(r"^/v1/appointments/([a-f0-9-]{36})/reschedule$")
SESSION_RE = re.compile(r"^/v1/consultations/([a-f0-9-]{36})$")
COMMAND_RE = re.compile(r"^/_foundation/v0/consultations/([a-f0-9-]{36})/(pause|resume)$")
MEDIA_RE = re.compile(r"^/v1/consultations/([a-f0-9-]{36})/media$")
CONSENT_LAB_PATH = "/_calendar/v1/synthetic-consent/"
CAPTURE_QUALITY_PATH = "/_calendar/v1/synthetic-capture-quality"
ORIGINAL_CUSTODY_PATH = "/_calendar/v1/synthetic-original/"
PRIVATE_PREVIEW_PATH = "/_calendar/v1/synthetic-private-preview/"
MAX_BODY = 4096


def _unique_pairs(pairs):
    obj={}
    for key,value in pairs:
        if key in obj:
            raise ValueError("duplicate_json_key")
        obj[key]=value
    return obj


def handler_factory(store, signing_secret, identity_verifier=None, *, appointments=None, workspace=None, consent_lab=None, original_custody=None, private_preview=None):
    if appointments is not None and identity_verifier is None:
        raise ValueError("calendar routes require verified OIDC")
    class Handler(BaseHTTPRequestHandler):
        server_version = "ABC-Foundation"
        sys_version = ""

        def log_message(self, fmt, *args):
            # Do not log authorization headers, request payload, or client identifiers.
            return

        def end_headers(self):
            self.send_header("Referrer-Policy", "no-referrer")
            super().end_headers()

        def _json(self, status, payload, *, allow=None):
            raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(raw)))
            if allow is not None:
                self.send_header("Allow", allow)
            self.end_headers()
            self.wfile.write(raw)

        def _calendar_browser_boundary(self):
            if workspace is None:
                return
            expected = f"127.0.0.1:{self.server.server_port}"
            if self.headers.get_all("Host") != [expected]:
                raise DomainError(403, "workspace_host_denied")
            origins = self.headers.get_all("Origin")
            if origins is not None and origins != [f"http://{expected}"]:
                raise DomainError(403, "workspace_origin_denied")
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                raise DomainError(403, "workspace_origin_denied")

        def _workspace_asset(self):
            from .calendar_workspace import asset_for
            found = asset_for(self.path, workspace)
            if found is None:
                raise DomainError(404, "not_found")
            mime, raw = found
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _actor(self):
            try:
                if identity_verifier is not None:
                    return identity_verifier.verify(self.headers.get("Authorization"))
                return verify_bearer(self.headers.get("Authorization"), signing_secret)
            except (AuthError, IdentityError, UnicodeError, ValueError):
                raise DomainError(401, "unauthenticated") from None

        def _body(self, *, strict=False):
            if strict and (len(self.headers.get_all("Content-Length") or [])!=1
                           or self.headers.get("Transfer-Encoding") is not None):
                raise DomainError(400, "invalid_body_length")
            if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
                raise DomainError(415, "json_required")
            cl = self.headers.get("Content-Length")
            if cl is None or len(cl)>5 or not cl.isascii() or not cl.isdigit() or not 0 < int(cl) <= MAX_BODY:
                raise DomainError(400, "invalid_body_length")
            try:
                data = json.loads(self.rfile.read(int(cl)), object_pairs_hook=_unique_pairs if strict else None)
            except (ValueError, UnicodeDecodeError):
                raise DomainError(400, "malformed_json") from None
            if not isinstance(data, dict):
                raise DomainError(400, "json_object_required")
            return data

        def _expected(self):
            v = self.headers.get("X-Expected-State-Version")
            if v is None or not v.isascii() or not v.isdigit():
                raise DomainError(400, "expected_version_required")
            return int(v)

        def _calendar_header(self, name):
            values = self.headers.get_all(name) or []
            if len(values)!=1:
                raise DomainError(400, "appointment_header_required")
            return values[0]

        def _calendar_expected(self):
            v=self._calendar_header("X-Expected-State-Version")
            if len(v)>10 or not v.isascii() or not v.isdecimal():
                raise DomainError(400, "expected_version_required")
            return int(v)

        def _attempt(self, action):
            try:
                return action()
            except DomainError as e:
                return self._json(e.status, {"error": e.code, "request_id": str(uuid.uuid4())})
            except Exception:
                # No raw exception or SQL / stack trace is ever returned to the caller.
                return self._json(500, {"error": "internal_failure", "request_id": str(uuid.uuid4())})

        def do_GET(self):
            def action():
                self._calendar_browser_boundary()
                if workspace is not None and self.path.startswith("/workspace/"):
                    return self._workspace_asset()
                if self.path == "/healthz":
                    return self._json(200, {"status": "ok", "capability": "OIDC_PG_LOOPBACK" if identity_verifier else "LOCAL_INTEGRATION_ONLY"})
                actor = self._actor()
                if workspace is not None:
                    path,_,query=self.path.partition("?")
                    if path==CHOICES_PATH:
                        return self._json(200,appointments.booking_choices(actor,*parse_choices(query)))
                    if path==AGENDA_PATH:
                        return self._json(200,appointments.agenda(actor,**query_params(query)))
                appointment = APPOINTMENT_RE.fullmatch(self.path)
                if appointments is not None and appointment:
                    return self._json(200, appointments.get(actor, appointment.group(1)))
                match = SESSION_RE.fullmatch(self.path)
                if not match:
                    raise DomainError(404, "not_found")
                return self._json(200, store.get(actor, match.group(1)))
            self._attempt(action)

        def do_PATCH(self):
            if self.path == "/healthz":
                return self._json(405, {"error": "method_not_allowed"}, allow="GET")
            self.send_error(501, "Unsupported method ('PATCH')")

        def do_POST(self):
            def action():
                self._calendar_browser_boundary()
                actor = self._actor()
                if workspace is not None:
                    if self.path == "/v1/clients":
                        return self._json(200,appointments.register_client(
                            actor,self._body(strict=True),self._calendar_header("Idempotency-Key")))
                    if self.path in (SEARCH,HISTORY):
                        return self._json(200,appointments.client_projection(
                            actor,self._body(strict=True),history=self.path==HISTORY))
                    if private_preview is not None and self.path.startswith(PRIVATE_PREVIEW_PATH):
                        action=self.path[len(PRIVATE_PREVIEW_PATH):]
                        return self._json(200,private_preview.handle(store,actor,action,self._body(strict=True)))
                    if original_custody is not None and self.path.startswith(ORIGINAL_CUSTODY_PATH):
                        action=self.path[len(ORIGINAL_CUSTODY_PATH):]
                        return self._json(200,original_custody.handle(store,actor,action,self._body(strict=True)))
                    if self.path==CAPTURE_QUALITY_PATH and consent_lab is not None and consent_lab.canonical:
                        from .synthetic_capture_quality import assess
                        return self._json(200,assess(store,actor,self._body(strict=True)))
                    if consent_lab is not None and self.path.startswith(CONSENT_LAB_PATH):
                        options={"preview_storage":True} if private_preview is not None else {}
                        result=consent_lab.transition(actor,self.path[len(CONSENT_LAB_PATH):],
                                                      self._body(strict=True),**options)
                        return self._json(200,result)
                    if self.path==CHECK:
                        body=self._body(strict=True)
                        if body.get("purpose")=="PREVIEW_STORAGE":
                            if private_preview is None:
                                raise DomainError(400,"calendar_client_invalid")
                            return self._json(200,check_client_consent(store,actor,body,synthetic_preview=True))
                        if consent_lab is not None and body.get("purpose") in ("CAPTURE","AI_PROCESSING"):
                            if not consent_lab.canonical:
                                return self._json(200,consent_lab.transition(actor,None,body,check=True))
                            return self._json(200,check_client_consent(store,actor,body,synthetic_preview=True))
                        return self._json(200,check_client_consent(store,actor,body))
                if appointments is not None:
                    if self.path == "/v1/appointments":
                        return self._json(200, appointments.create(
                            actor, self._body(strict=True), self._calendar_header("Idempotency-Key")))
                    move = MOVE_APPOINTMENT_RE.fullmatch(self.path)
                    if move:
                        return self._json(200, appointments.reschedule(
                            actor, move.group(1), self._body(strict=True), self._calendar_header("Idempotency-Key"),
                            self._calendar_expected()))
                if self.path == "/v1/consultations":
                    if workspace is not None:
                        obj = store.create(actor, self._body(strict=True),
                                           self._calendar_header("Idempotency-Key"), bind_appointment=True)
                    else:
                        obj = store.create(actor, self._body(), self.headers.get("Idempotency-Key"))
                    return self._json(200, obj)
                match = COMMAND_RE.fullmatch(self.path)
                if match:
                    body = self._body()
                    if body:
                        raise DomainError(400, "unexpected_command_body")
                    result = store.checkpoint_command(
                        actor, match.group(1), match.group(2),
                        self._expected(), self.headers.get("Idempotency-Key"))
                    return self._json(200, result)
                # This is a deny-first PRECAPTURE CHECK only. No request body
                # or image bytes are read, retained, or sent to a model.
                media = MEDIA_RE.fullmatch(self.path)
                if media:
                    preflight = getattr(store, "authorize_capture_preflight", None)
                    if not callable(preflight):
                        raise DomainError(403, "pre_capture_authority_unavailable")
                    preview={"synthetic_preview":True} if consent_lab is not None and consent_lab.canonical else {}
                    result = preflight(actor, media.group(1), self._expected(), **preview)
                    if (not isinstance(result, dict)
                            or result.get("consent_checked") is not True
                            or result.get("capture_authorized") is not False
                            or result.get("customer_media_accepted") is not False):
                        raise DomainError(403, "pre_capture_authority_untrusted")
                    raise DomainError(501, "capability_not_implemented")
                # No unverified consent, media, business, or model adapters.
                if self.path.startswith("/v1/"):
                    raise DomainError(501, "capability_not_implemented")
                raise DomainError(404, "not_found")
            self._attempt(action)

    return Handler


def create_http_server(store, secret, host="127.0.0.1", port=0):
    if host not in ("127.0.0.1", "::1"):
        raise ValueError("LOCAL_INTEGRATION_ONLY: non-loopback listen refused")
    if not isinstance(secret, str) or len(secret.encode("utf-8")) < 32:
        raise ValueError("min 32-byte local test signing secret required")
    return ThreadingHTTPServer((host, port), handler_factory(store, secret))



def create_oidc_pg_http_server(store, identity_verifier, host="127.0.0.1", port=0, *, appointments=None, calendar_workspace=False, consent_lab=None, original_custody=None, private_preview=None):
    """Real asymmetric OIDC verifier + PostgreSQL memberships, but loopback-only.

    This intentionally is NOT a public ingress. Production reverse proxy/TLS,
    abuse controls, auditing, trusted network and real IdP credentials are pending.
    """
    if host not in ("127.0.0.1", "::1"):
        raise ValueError("OIDC_PG_LOOPBACK: no public bind permitted")
    if identity_verifier is None:
        raise ValueError("verified OIDC configuration required")
    if consent_lab is not None:
        from .consent_lab import ConsentLab, ISSUER
        from .pg_store import PostgresStore
        if (type(consent_lab) is not ConsentLab or not calendar_workspace
            or getattr(identity_verifier,"issuer",None)!=ISSUER
            or (consent_lab.canonical and type(store) is not PostgresStore)):
            raise ValueError("consent lab requires an explicit workspace and the synthetic issuer")
    if original_custody is not None:
        from .synthetic_original_custody import OriginalCustody
        if type(original_custody) is not OriginalCustody or consent_lab is None or not consent_lab.canonical:
            raise ValueError("fixture custody requires the canonical synthetic preview")
    if private_preview is not None:
        from .synthetic_private_preview import PrivatePreview
        if type(private_preview) is not PrivatePreview or original_custody is None:
            raise ValueError("private preview requires explicit synthetic original custody")
    workspace = None
    if calendar_workspace:
        if host != "127.0.0.1" or appointments is None:
            raise ValueError("calendar workspace requires the IPv4 loopback appointment service")
        from .calendar_workspace import assets
        workspace = assets(consent_lab=consent_lab is not None,
                           capture_quality=consent_lab is not None and consent_lab.canonical,
                           original_custody=original_custody is not None,
                           private_preview=private_preview is not None)
    return ThreadingHTTPServer((host, port), handler_factory(
        store, None, identity_verifier, appointments=appointments, workspace=workspace, consent_lab=consent_lab, original_custody=original_custody,
        private_preview=private_preview))
