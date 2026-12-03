"""ENG05: reproducible, no-retention official TRGS530 PDF byte receipt.

Use in an isolated ephemeral runner; never commit raw third-party PDFs.
The full-file SHA256 attests bytes fetched, NOT a publisher-signed file,
licence to commercialise, current legal interpretation, practitioner review,
or ENG05/ENG06 authorisation.
"""
from __future__ import annotations
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
from datetime import datetime,timezone
import ssl
from urllib.parse import urlparse
from urllib.request import Request, build_opener, HTTPSHandler, HTTPRedirectHandler

OFFICIAL={
 "BGW":"https://www.bgw-online.de/resource/blob/20628/29cbf999ca5c2d91e741fa6964c6c619/trgs530-gefahrstoffe-friseurhandwerk-data.pdf",
 "BAUA":"https://www.baua.de/DE/Angebote/Rechtstexte-und-Technische-Regeln/Regelwerk/TRGS/pdf/TRGS-530.pdf?__blob=publicationFile",
}
# Exact public endpoints confirmed in the publisher's register. Preserve the
# archived URLs for the historical v1 receipt and current compatibility.
CURRENT_OFFICIAL={
 "BGW":"https://www.bgw-online.de/resource/blob/20628/5f65bd1bb394e88d7ba969b57d2d26e5/trgs530-gefahrstoffe-friseurhandwerk-data.pdf",
 "BAUA":"https://www.baua.de/DE/Angebote/Regelwerk/TRGS/pdf/TRGS-530.pdf?__blob=publicationFile",
}
_PUBLISHER_BY_URL={url:label for refs in (OFFICIAL,CURRENT_OFFICIAL)
                   for label,url in refs.items()}
HISTORICAL_BGWSHA="356fc7d7ef4d4dc56ae687c72dfbf00d156b65ae494553f15f0060d7b46b5628"
MAX_BYTES=6_000_000
PDF_BEGIN=b"%PDF-"
SAFE_FIELDS=("source_document_sha256","source_bytes","pdf_pages",
  "publisher","requested_url","resolved_url","pdf_identity_checked",
  "source_bytes_verified","source_edition","retrieved_at_utc")


class SourceFetchError(ValueError):
    pass


def _allowed(url):
    if not isinstance(url,str) or url not in _PUBLISHER_BY_URL:
        raise SourceFetchError("non_pinned_url")
    p=urlparse(url)
    if (p.scheme!="https" or p.hostname not in
        {"www.bgw-online.de","www.baua.de"} or p.port is not None
        or p.username is not None or p.password is not None
        or p.fragment):
        raise SourceFetchError("source_origin_invalid")
    return url


class BoundedRedirects(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        _allowed(newurl)
        if _PUBLISHER_BY_URL[_allowed(req.full_url)]!=_PUBLISHER_BY_URL[newurl]:
            raise SourceFetchError("cross_publisher_redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def verify_pdf_bytes(data,*,requested_url,resolved_url):
    """Strict PDF structure and 2023 rule identity, no legal approval."""
    _allowed(requested_url);_allowed(resolved_url)
    if _PUBLISHER_BY_URL[requested_url]!=_PUBLISHER_BY_URL[resolved_url]:
        raise SourceFetchError("cross_publisher_redirect")
    if (not isinstance(data,bytes) or not 32_000<=len(data)<=MAX_BYTES
        or not data.startswith(PDF_BEGIN)
        or b"%%EOF" not in data[-2048:]):
        raise SourceFetchError("not_complete_bounded_pdf")
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise SourceFetchError("pypdf_dependency_unavailable") from exc
    try:
        reader=PdfReader(io.BytesIO(data),strict=True)
        if len(reader.pages)!=15:
            raise SourceFetchError("unexpected_pdf_page_count")
        front=reader.pages[0].extract_text() or ""
        words=("TRGS 530","Friseurhandwerk","20.04.2023")
        if not all(x in front for x in words):
            raise SourceFetchError("document_title_or_edition_mismatch")
    except SourceFetchError:
        raise
    except Exception as exc:
        raise SourceFetchError("pdf_parser_or_document_identity_failed") from exc
    label=_PUBLISHER_BY_URL[requested_url]
    return {
      "contract":"abc.eng05.actual-pdf-byte-receipt.v1.review",
      "source_document_sha256":hashlib.sha256(data).hexdigest(),
      "source_bytes":len(data),"pdf_pages":15,"publisher":label,
      "requested_url":requested_url,"resolved_url":resolved_url,
      "pdf_identity_checked":True,"source_bytes_verified":True,
      "source_edition":"TRGS530_FASSUNG_20_04_2023",
      "not_publisher_signed_checksum":True,
      "rights_cleared":False,"expert_signatures_verified":0,
      "eng05_knowledge_ingestion_authorized":False,
      "eng05_to_eng06_dispatch_authorized":False,
      "customer_release_approved":False
    }


def download_one(url,opener=None):
    _allowed(url)
    opener=opener or build_opener(HTTPSHandler(context=ssl.create_default_context()),
                                   BoundedRedirects())
    req=Request(url,headers={"User-Agent":"ABC-ENG05-Verification/1.0",
                              "Accept":"application/pdf"})
    try:
        with opener.open(req,timeout=18) as response:
            final=response.geturl()
            _allowed(final)
            content_type=response.headers.get("Content-Type","").lower().split(";")[0]
            if content_type not in ("application/pdf","application/octet-stream"):
                raise SourceFetchError("unexpected_content_type")
            initial=response.headers.get("Content-Length")
            if initial is not None and int(initial)>MAX_BYTES:
                raise SourceFetchError("oversize_document")
            blob=response.read(MAX_BYTES+1)
            if len(blob)>MAX_BYTES:
                raise SourceFetchError("oversize_document")
    except SourceFetchError:
        raise
    except Exception as exc:
        raise SourceFetchError("official_source_transport_unavailable") from exc
    return verify_pdf_bytes(blob,requested_url=url,resolved_url=final)


def probe():
    attempts=[]
    for publisher in ("BGW","BAUA"):
        try:
            result=download_one(OFFICIAL[publisher])
            return {**result,"attempts":attempts,
                "verification_status":"ACTUAL_SOURCE_BYTES_VERIFIED",
                "requires_independent_publisher_checksum":True}
        except SourceFetchError as exc:
            attempts.append({"publisher":publisher,
                 "status":"FETCH_OR_VALIDATION_FAILED","reason":str(exc)})
    return {
      "contract":"abc.eng05.actual-pdf-byte-receipt.v1.review",
      "verification_status":"NO_VERIFIED_PDF_BYTES",
      "source_document_sha256":None,
      "source_bytes_verified":False,
      "attempts":attempts,"rights_cleared":False,
      "expert_signatures_verified":0,
      "eng05_knowledge_ingestion_authorized":False,
      "eng05_to_eng06_dispatch_authorized":False,
      "customer_release_approved":False}


def compare_current_official():
    """Run both publisher paths independently; persist metadata only.

    Different serialization under the same edition is not proof of a legal
    change or permission; the previously reviewed hash is never overwritten.
    """
    sources={}
    for name,url in CURRENT_OFFICIAL.items():
        try:
            receipt=download_one(url)
            sources[name]={
                "fetch_status":"PDF_BYTES_VERIFIED",
                **{key:receipt[key] for key in SAFE_FIELDS if key in receipt},
                "matches_historical_bgw_sha256":
                    receipt["source_document_sha256"]==HISTORICAL_BGWSHA,
            }
        except SourceFetchError as exc:
            sources[name]={"fetch_status":"NOT_VERIFIED","requested_url":url,
                           "failure_code":str(exc)}
    verified=[row for row in sources.values() if row["fetch_status"]=="PDF_BYTES_VERIFIED"]
    distinct_hashes=len({row["source_document_sha256"] for row in verified})
    relation=("BYTE_IDENTICAL" if distinct_hashes==1 else "DIFFERENT_BYTES_SAME_EDITION_LABEL"
              ) if len(verified)==2 else "INSUFFICIENT_VERIFIED_PUBLISHERS"
    return {
        "contract":"abc.eng05.trgs530-independent-publisher-compare.v1.review",
        "checked_at_utc":datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "compared_sources":sources,"verified_publisher_count":len(verified),
        "publisher_byte_relation":relation,
        "historical_bgw_sha256":HISTORICAL_BGWSHA,
        "publisher_signed_checksum_verified":False,
        "legal_currentness_or_reuse_authority_verified":False,
        "specialist_review_verified":False,
        "eng05_knowledge_ingestion_authorized":False,
        "eng05_to_eng06_dispatch_authorized":False,
        "customer_release_approved":False,
    }



def main():
    p=argparse.ArgumentParser()
    p.add_argument("--probe",action="store_true")
    p.add_argument("--compare-current",action="store_true")
    p.add_argument("--input-file",default=None)
    p.add_argument("--source",choices=list(OFFICIAL),default="BGW")
    p.add_argument("--output",default=None)
    args=p.parse_args()
    if sum(map(bool,(args.probe,args.compare_current,args.input_file)))!=1:
        p.error("choose exactly one of --probe, --compare-current or --input-file")
    if args.compare_current:
        result=compare_current_official()
    elif args.probe:
        result=probe()
    else:
        source=Path(args.input_file)
        if not source.is_file():
            raise SystemExit("source_file_missing")
        if source.stat().st_size>MAX_BYTES:
            raise SystemExit("source_file_oversized")
        try:
            receipt=verify_pdf_bytes(source.read_bytes(),
               requested_url=OFFICIAL[args.source],resolved_url=OFFICIAL[args.source])
        except SourceFetchError as exc:
            raise SystemExit("source_file_verification_denied: "+str(exc)) from exc
        result={**receipt,"verification_status":"LOCAL_SOURCE_BYTES_VERIFIED_UNTRUSTED_SUPPLY"}
    out=json.dumps(result,sort_keys=True,separators=(",",":"))
    print("ENG05_TRGS530_SOURCE_BYTE_RECEIPT="+out)
    if args.output:
        Path(args.output).write_text(out+"\n",encoding="utf-8")
    # A blocked download never passes as a verified digest. The separate
    # report-only probe step cannot approve professional use by itself.
    return 0


if __name__=="__main__":
    raise SystemExit(main())
