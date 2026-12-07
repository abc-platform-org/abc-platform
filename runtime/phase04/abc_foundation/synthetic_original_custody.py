"""Immutable custody for built-in trial originals; no real media or bytes returned."""
import os
from uuid import UUID

import psycopg
from psycopg.conninfo import conninfo_to_dict

from .consent_lab import ISSUER
from .oidc import Principal
from .pg_store import PostgresStore
from .store import DomainError
from .synthetic_capture_quality import _measure, _sample

_RECEIPT_ERROR = {"fixture_original_invalid":400,"fixture_original_denied":403,
                  "fixture_original_missing":404,"fixture_original_conflict":409}
_FIELDS = {
    "register":{"session_id","fixture","request_id"},
    "read":{"session_id"},
    "check":{"session_id","asset_id"},
}


def _uuid(value):
    try:
        identifier=UUID(value)
        if str(identifier)!=value:
            raise ValueError
    except (AttributeError,TypeError,ValueError):
        raise DomainError(400,"fixture_original_invalid") from None
    return identifier


class OriginalCustody:
    def __init__(self, dsn):
        address=conninfo_to_dict(dsn)
        if (os.getenv("ABC_ENV")!="LOCAL_INTEGRATION_ONLY" or address.get("host")!="127.0.0.1"
                or address.get("hostaddr","127.0.0.1")!="127.0.0.1"
                or address.get("dbname")!="abc_phase04_ci" or "service" in address):
            raise ValueError("original custody requires the disposable loopback database")
        self._database=PostgresStore(dsn)

    @staticmethod
    def _check_role(con):
        role=con.execute("""SELECT pg_has_role(current_user,'abc_fixture_original_runtime','USAGE') AS allowed,
           pg_has_role(current_user,'abc_fixture_original_broker','MEMBER') AS custodian,
           pg_has_role(current_user,'abc_salon_consent_projector','MEMBER') AS projector,
           pg_has_role(current_user,'abc_app','MEMBER') AS app,
           pg_has_role(current_user,'abc_consent_lab_runtime','MEMBER') AS lab,
           rolsuper OR rolbypassrls OR rolcreaterole AS elevated
           FROM pg_catalog.pg_roles WHERE rolname=current_user""").fetchone()
        if not role or not role["allowed"] or any(role[key] for key in ("custodian","projector","app","lab","elevated")):
            raise DomainError(503,"invalid_fixture_original_database_role")

    def handle(self,store,actor,action,body):
        if type(actor) is not Principal or actor.issuer!=ISSUER:
            raise DomainError(403,"fixture_original_denied")
        fields=_FIELDS.get(action)
        if type(body) is not dict or fields is None or (
             set(body)!=fields and not (action=="read" and set(body)==fields|{"asset_id"})):
            raise DomainError(400,"fixture_original_invalid")
        sid=_uuid(body["session_id"])
        request=_uuid(body["request_id"]) if "request_id" in body else None
        asset=_uuid(body["asset_id"]) if "asset_id" in body else None
        if action=="register" and body["fixture"] not in ("REFERENCE","REFERENCE_ALT"):
            raise DomainError(400,"fixture_original_quality_required")
        try:
            session=store.get(actor,str(sid))
        except DomainError as exc:
            if exc.status in (403,404):
                raise DomainError(403,"fixture_original_denied") from None
            raise
        version=session.get("state_version")
        if (session.get("session_id")!=str(sid) or type(version) is not int
                or not 0<=version<=2147483647 or session.get("state")!="CREATED"):
            raise DomainError(403,"fixture_original_denied")
        pixels=None
        fixture=body.get("fixture")
        if action=="register":
            # Measure again; the browser's last reported result is not authority.
            measured=_measure(fixture)
            if measured["status"]!="READY_FOR_SYNTHETIC_REVIEW":
                raise DomainError(400,"fixture_original_quality_required")
            pixels=_sample(fixture).convert("RGB").tobytes()
        with self._database._connect() as con:
            self._check_role(con)
            con.execute("SELECT set_config('abc.fixture_subject',%s,true),set_config('abc.fixture_issuer',%s,true)",
                        (actor.subject,actor.issuer))
            try:
                answer=con.execute("SELECT abc_fixture_originals.transact(%s,%s,%s,%s,%s,%s,%s) AS receipt",
                                   (action.upper(),sid,version,request,asset,fixture,pixels)).fetchone()["receipt"]
            except psycopg.errors.RaiseException as exc:
                code=exc.diag.message_primary
                if code not in _RECEIPT_ERROR:
                    raise
                raise DomainError(_RECEIPT_ERROR[code],code) from None
            if (not isinstance(answer,dict) or answer.get("session_id")!=str(sid)
                    or answer.get("state_version")!=version or answer.get("synthetic_only") is not True
                    or answer.get("handoff_authorized") is not False or answer.get("customer_media_accepted") is not False):
                raise DomainError(500,"fixture_original_invalid_receipt")
            return answer
