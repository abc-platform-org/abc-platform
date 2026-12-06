"""Frozen createClient binding; separate from consultation or consent authority."""
from collections.abc import Mapping
import re
import unicodedata

from .calendar_clients import _valid
from .store import DomainError

_KEY = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
_BIDI_CTL = frozenset({"LRE","RLE","LRO","RLO","PDF","LRI","RLI","FSI","PDI"})
_STATUS = {"client_registration_invalid":400,"client_registration_denied":403,
           "client_registration_conflict":409}


def register(con, body, key):
    from psycopg.errors import RaiseException

    if (not isinstance(body,Mapping) or not {"branch_id","display_name"}<=body.keys()
        <={"branch_id","display_name","preferred_language"} or not _valid(body["branch_id"])
        or not isinstance(key,str) or not _KEY.fullmatch(key)):
        raise DomainError(400,"client_registration_invalid")
    raw=body["display_name"]
    if not isinstance(raw,str):
        raise DomainError(400,"client_registration_invalid")
    name=unicodedata.normalize("NFC",raw)
    if (not _valid(name) or len(name)>120
        or any(unicodedata.bidirectional(x) in _BIDI_CTL for x in name)
        or not any(unicodedata.category(x).startswith(("L","N")) for x in name)):
        raise DomainError(400,"client_registration_invalid")
    lang=body.get("preferred_language")
    if "preferred_language" in body and lang not in ("fa","en","other"):
        raise DomainError(400,"client_registration_invalid")
    try:
        row=con.execute("SELECT abc_calendar.register_client(%s,%s,%s,%s) AS profile",
                        (body["branch_id"],name,lang,key)).fetchone()
    except RaiseException as exc:
        error=exc.diag.message_primary
        if error in _STATUS:
            raise DomainError(_STATUS[error],error) from None
        raise
    return row["profile"]
