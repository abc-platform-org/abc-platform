"""Private, review-only preview derived from the exact locked synthetic original."""
import base64
import hashlib
import os

import psycopg
from psycopg.conninfo import conninfo_to_dict
from PIL import Image

from .consent_lab import ISSUER
from .oidc import Principal
from .pg_store import PostgresStore
from .store import DomainError
from .synthetic_original_custody import _uuid
from .synthetic_preview_visual import DEFAULT_VARIANT, PALETTES, SIZE, compose_verified_preview, png_bytes

_ERRORS={"fixture_preview_invalid":400,"fixture_preview_denied":403,"fixture_preview_storage_required":403,
         "fixture_preview_missing":404,"fixture_preview_stale":409,"fixture_studio_variant_unavailable":409}
_FIELDS={"prepare":{"session_id","asset_id","request_id"},"render":{"session_id","job_id"},
         "view":{"session_id"},"check":{"session_id","job_id"}}


class PrivatePreview:
    """A separate physical test login; no subscriber or managed runtime access."""

    def __init__(self, dsn):
        args=conninfo_to_dict(dsn)
        if (os.getenv("ABC_ENV")!="LOCAL_INTEGRATION_ONLY" or args.get("host")!="127.0.0.1"
            or args.get("hostaddr","127.0.0.1")!="127.0.0.1"
            or args.get("dbname")!="abc_phase04_ci" or "service" in args):
            raise ValueError("private preview requires the disposable loopback database")
        self._db=PostgresStore(dsn)

    def _call(self,actor,operation,sid,version,*,asset=None,request=None,job=None,pixels=None,variant=None):
        with self._db._connect() as con:
            role=con.execute("""SELECT pg_has_role(current_user,'abc_fixture_preview_runtime','USAGE') AS allowed,
                  pg_has_role(current_user,'abc_fixture_preview_broker','MEMBER') AS broker,
                  pg_has_role(current_user,'abc_fixture_original_runtime','MEMBER') AS original_runtime,
                  pg_has_role(current_user,'abc_fixture_original_broker','MEMBER') AS original_broker,
                  pg_has_role(current_user,'abc_app','MEMBER') AS app,
                  pg_has_role(current_user,'abc_consent_lab_runtime','MEMBER') AS lab,
                  rolsuper OR rolbypassrls OR rolcreaterole AS elevated
                 FROM pg_catalog.pg_roles WHERE rolname=current_user""").fetchone()
            if not role or not role["allowed"] or any(role[k] for k in role if k!="allowed"):
                raise DomainError(503,"invalid_fixture_preview_database_role")
            con.execute("SELECT set_config('abc.fixture_subject',%s,true),set_config('abc.fixture_issuer',%s,true)",
                        (actor.subject,actor.issuer))
            try:
                row=con.execute("SELECT * FROM abc_fixture_previews.transact(%s,%s,%s,%s,%s,%s,%s,%s)",
                                (operation,sid,version,asset,request,job,pixels,variant)).fetchone()
            except psycopg.errors.RaiseException as exc:
                code=exc.diag.message_primary
                if code not in _ERRORS:
                    raise
                raise DomainError(_ERRORS[code],code) from None
            result=row["receipt"] if row else None
            if (not isinstance(result,dict) or result.get("session_id")!=str(sid)
                or result.get("state_version")!=version or result.get("synthetic_only") is not True
                or result.get("execution_authorized") is not False or result.get("customer_media_accepted") is not False):
                raise DomainError(500,"fixture_preview_invalid_receipt")
            return result,row["internal_pixels"]

    def handle(self,store,actor,action,body):
        if type(actor) is not Principal or actor.issuer!=ISSUER:
            raise DomainError(403,"fixture_preview_denied")
        fields=_FIELDS.get(action)
        optional={"prepare":{"variant"},"view":{"job_id","variant"}}.get(action,set())
        if type(body) is not dict or fields is None or not fields<=set(body)<=fields|optional:
            raise DomainError(400,"fixture_preview_invalid")
        if "variant" in body and (not isinstance(body["variant"],str) or body["variant"] not in PALETTES):
            raise DomainError(409,"fixture_studio_variant_unavailable")
        sid=_uuid(body["session_id"])
        parameters={k:_uuid(body[raw]) for k,raw in (("asset","asset_id"),("request","request_id"),("job","job_id"))
                    if raw in body}
        if "variant" in body:
            parameters["variant"]=body["variant"]
        try:
            session=store.get(actor,str(sid))
        except DomainError as exc:
            if exc.status in (403,404):
                raise DomainError(403,"fixture_preview_denied") from None
            raise
        version=session.get("state_version")
        if (session.get("session_id")!=str(sid) or type(version) is not int
            or not 0<=version<=2147483647 or session.get("state")!="CREATED"):
            raise DomainError(403,"fixture_preview_denied")
        if action=="render":
            # SOURCE and FINISH use separate transactions. Never keep old
            # authority over CPU work, and never expose source pixels to HTTP.
            prepared,pixels=self._call(actor,"SOURCE",sid,version,**parameters)
            if prepared["status"]=="REVIEW_ONLY":
                return self._call(actor,"CHECK",sid,version,**parameters)[0]
            try:
                captured=bytes(pixels) if pixels is not None else None
                variant=prepared.get("variant")
                if variant not in PALETTES:
                    raise ValueError("unavailable persisted variant")
                # Preserve the original renderer call for existing warm receipts.
                derived,source_digest,_=(compose_verified_preview(captured) if variant==DEFAULT_VARIANT
                    else compose_verified_preview(captured,variant))
            except ValueError:
                raise DomainError(409,"fixture_preview_pixel_guard_failed") from None
            if source_digest!=prepared.get("source_digest"):
                raise DomainError(409,"fixture_preview_source_mismatch")
            return self._call(actor,"FINISH",sid,version,pixels=derived,**parameters)[0]
        answer,pixels=self._call(actor,action.upper(),sid,version,**parameters)
        if action=="view":
            # Only derived, checksum-verified synthetic RGB can be displayed.
            dimensions=b"".join(n.to_bytes(4,"big") for n in SIZE)
            if (not pixels or len(pixels)!=SIZE[0]*SIZE[1]*3
                or hashlib.sha256(dimensions+bytes(pixels)).hexdigest()!=answer.get("preview_digest")):
                raise DomainError(500,"fixture_preview_invalid_receipt")
            image=Image.frombytes("RGB",SIZE,bytes(pixels))
            answer={**answer,"preview_data_url":"data:image/png;base64,"+base64.b64encode(png_bytes(image)).decode("ascii")}
        return answer
