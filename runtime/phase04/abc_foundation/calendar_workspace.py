"""Allowlisted ABC shell for the opt-in loopback calendar integration."""
from pathlib import Path
from urllib.parse import urlsplit

_WORKSPACE = Path(__file__).resolve().parents[3] / "prototypes/phase03/reference-workspace/studio-workspace"
_AGENDA = '<script src="calendar-agenda.js" defer></script>'
_PICKER = '<script src="calendar-booking-picker.js" defer></script>'
_CUSTOMER = '<script src="calendar-customer.js" defer></script>'
_CONSULT = '<script src="calendar-consultation.js" defer></script>'
_SCRIPTS = '<script src="calendar-product.js" defer></script>'
_STUDIO = '<script src="studio.js?'
_STYLE = '<link rel="stylesheet" href="calendar-product.css">'
_FILES = {
    "style.css": "text/css", "calendar-product.css": "text/css",
    "fixture-pulse.js": "text/javascript", "studio.js": "text/javascript",
    "calendar-product.js": "text/javascript", "calendar-agenda.js": "text/javascript", "calendar-booking-picker.js": "text/javascript",
    "calendar-customer.js": "text/javascript", "calendar-consultation.js": "text/javascript",
    **{f"assets/{name}.webp": "image/webp" for name in ("m0","m1","m2","w0","w1","w2","salon")},
}


def assets(*, consent_lab=False, capture_quality=False, original_custody=False, private_preview=False):
    """Load known assets once; no request-controlled path is read from disk."""
    document = (_WORKSPACE / "index.html").read_text(encoding="utf-8")
    if document.count("connect-src 'none'") != 1 or document.count(_STUDIO) != 1:
        raise ValueError("unexpected calendar workspace shell")
    document = document.replace("connect-src 'none'", "connect-src 'self'").replace(
        _STUDIO, f"{_STYLE}\n{_AGENDA}\n{_CUSTOMER}\n{_PICKER}\n{_CONSULT}\n{_SCRIPTS}\n{_STUDIO}")
    if consent_lab:
        document = document.replace("<head>", '<head><meta name="abc-consent-lab" content="synthetic">', 1)
    result = {"/workspace/": ("text/html; charset=utf-8", document.encode("utf-8"))}
    for name, mime in _FILES.items():
        result[f"/workspace/{name}"] = (mime, (_WORKSPACE / name).read_bytes())
    if consent_lab:
        for name,mime in (("consent-lab.html","text/html"),("consent-lab.js","text/javascript"),("consent-lab.css","text/css")):
            result[f"/workspace/{name}"] = (mime+"; charset=utf-8",(_WORKSPACE/name).read_bytes())
    if consent_lab and capture_quality:
        name="consent-lab.html"
        mime,body=result[f"/workspace/{name}"]
        body=body.replace(b"</head>",b'<script src="capture-quality.js" defer></script>\n</head>',1)
        result[f"/workspace/{name}"]=(mime,body)
        result["/workspace/capture-quality.js"]=("text/javascript; charset=utf-8",
                                               (_WORKSPACE/"capture-quality.js").read_bytes())
    if consent_lab and capture_quality and original_custody:
        mime,body=result["/workspace/consent-lab.html"]
        body=body.replace(b"</head>",b'<script src="original-custody.js" defer></script>\n</head>',1)
        result["/workspace/consent-lab.html"]=(mime,body)
        result["/workspace/original-custody.js"]=("text/javascript; charset=utf-8",
                                                 (_WORKSPACE/"original-custody.js").read_bytes())
    if consent_lab and capture_quality and original_custody and private_preview:
        mime,body=result["/workspace/consent-lab.html"]
        # Built-in PNG is displayed only in this enabled local surface.
        body=body.replace(b'style-src \'self\';',b'style-src \'self\'; img-src data:;',1)
        body=body.replace(b"</head>",b'<meta name="abc-private-preview" content="enabled">\n<script src="private-preview.js" defer></script>\n</head>',1)
        result["/workspace/consent-lab.html"]=(mime,body)
        result["/workspace/private-preview.js"]=("text/javascript; charset=utf-8",(_WORKSPACE/"private-preview.js").read_bytes())
    return result


def asset_for(path, files):
    # Static links use cache-busting queries. Reject alternate authorities and fragments.
    try:
        parts = urlsplit(path)
    except ValueError:
        return None
    if not parts.netloc and not parts.scheme and not parts.fragment:
        return files.get(parts.path)
    return None
