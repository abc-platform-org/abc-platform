"""Explicitly injected, disposable synthetic consent lab. Never grants execution."""
from collections.abc import Mapping
import os
from uuid import UUID

import psycopg
from psycopg.conninfo import conninfo_to_dict

from .oidc import Principal
from .pg_store import PostgresStore
from .store import DomainError

PATH = "/_calendar/v1/synthetic-consent/"
ISSUER = "https://calendar.example.test/realm"
PURPOSES = ("CAPTURE", "AI_PROCESSING", "PREVIEW_STORAGE")
DISCLOSURE = "synthetic-consent.1"
_MODES = {"status":"STATUS", "ack":"ACK", "approve":"APPROVE", "reject":"REJECT", "withdraw":"WITHDRAW"}
_ERRORS = {"consent_lab_denied":403, "consent_lab_invalid":400, "consent_lab_conflict":409}


def _id(raw):
    try:
        value = UUID(raw)
        if str(value) != raw:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        raise DomainError(400,"consent_lab_invalid") from None
    return value


class ConsentLab:
    def __init__(self, dsn, *, canonical=False):
        args = conninfo_to_dict(dsn)
        if (os.getenv("ABC_ENV") != "LOCAL_INTEGRATION_ONLY" or args.get("host") != "127.0.0.1"
            or args.get("hostaddr", "127.0.0.1") != "127.0.0.1"
            or args.get("dbname") != "abc_phase04_ci" or "service" in args):
            raise ValueError("consent lab requires the disposable loopback integration database")
        self._db = PostgresStore(dsn)
        self._canonical = canonical is True

    @property
    def canonical(self):
        return self._canonical

    def transition(self, principal, action, body, *, check=False, preview_storage=False):
        if type(principal) is not Principal or principal.issuer != ISSUER:
            raise DomainError(403,"consent_lab_denied")
        mode = "CHECK" if check else _MODES.get(action)
        fields={"session_id","purpose"}
        if mode not in ("STATUS","CHECK"):
            fields.add("evidence_id")
        if mode=="ACK":
            fields.add("disclosure_version")
        if mode is None or not isinstance(body, Mapping) or set(body)!=fields or body["purpose"] not in PURPOSES:
            raise DomainError(400,"consent_lab_invalid")
        if body["purpose"]=="PREVIEW_STORAGE" and (not self.canonical or preview_storage is not True):
            raise DomainError(403,"consent_lab_denied")
        if mode=="ACK" and body["disclosure_version"]!=DISCLOSURE:
            raise DomainError(400,"consent_lab_invalid")
        sid=_id(body["session_id"])
        ref=_id(body["evidence_id"]) if "evidence_id" in body else None
        with self._db._connect() as con:
            role=con.execute("""SELECT pg_has_role(current_user,'abc_consent_lab_runtime','USAGE') AS allowed,
              pg_has_role(current_user,'abc_consent_lab_broker','MEMBER') AS broker,
              pg_has_role(current_user,'abc_app','MEMBER') AS app,
              pg_has_role(current_user,'abc_calendar_runtime','MEMBER') AS calendar,
              rolsuper OR rolbypassrls OR rolcreaterole AS elevated
              FROM pg_catalog.pg_roles WHERE rolname=current_user""").fetchone()
            if not role or not role["allowed"] or any(role[k] for k in ("broker","app","calendar","elevated")):
                raise DomainError(503,"invalid_consent_lab_database_role")
            con.execute("""SELECT set_config('abc.lab_subject',%s,true),set_config('abc.lab_issuer',%s,true),
                         set_config('abc.lab_projection',%s,true)""",
                        (principal.subject,principal.issuer,"1" if self.canonical else "0"))
            try:
                obj=con.execute("SELECT abc_consent_lab.transition(%s,%s,%s,%s,%s) AS receipt",
                    (mode,sid,body["purpose"],ref,body.get("disclosure_version"))).fetchone()["receipt"]
            except (psycopg.errors.UniqueViolation,psycopg.errors.ExclusionViolation):
                raise DomainError(409,"consent_lab_conflict") from None
            except psycopg.errors.RaiseException as exc:
                code=exc.diag.message_primary
                if code not in _ERRORS:
                    raise
                raise DomainError(_ERRORS[code],code) from None
            if not isinstance(obj,dict) or obj.get("execution_authorized") is not False or obj.get("synthetic_only") is not True:
                raise DomainError(500,"consent_lab_invalid_receipt")
            if check and obj.get("evidence_verified") is not True:
                raise DomainError(403,"verified_purpose_consent_required")
            if check:
                return {k:obj[k] for k in ("purpose","evidence_verified","execution_authorized")}
            return obj
