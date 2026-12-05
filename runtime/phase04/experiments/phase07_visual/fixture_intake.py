"""Exercise Phase 07 media lifecycle with generated grids, not customer photos.

This synchronous in-memory harness has no upload, file, network, API, camera,
or production adapter. Its QA values apply only to the five built-in grids.
"""
from dataclasses import dataclass, field
from hashlib import sha256
from itertools import count

CAPTURE = "CAPTURE"
PROCESS = "AI_PROCESSING"
STORE = "PREVIEW_STORAGE"
PURPOSES = frozenset((CAPTURE, PROCESS, STORE))
WIDTH = 32


class Denied(ValueError):
    """Stable synthetic refusal code."""


def grid(name):
    if name == "dark":
        return bytes([12]) * WIDTH**2
    if name == "bright":
        return bytes([245]) * WIDTH**2
    if name == "flat":
        return bytes([128]) * WIDTH**2
    if name in ("clear", "alternate"):
        shift = 0 if name == "clear" else 1
        return bytes(80 if (x // 4 + y // 4 + shift) % 2 else 176
                     for y in range(WIDTH) for x in range(WIDTH))
    raise Denied("SYNTHETIC_FIXTURE_REQUIRED")


def quality(data):
    mean = sum(data) / len(data)
    contrast = max(data) - min(data)
    if not 40 <= mean <= 215:
        return "LIGHTING"
    if contrast < 32:
        return "LOW_CONTRAST"
    return None


@dataclass(frozen=True)
class Asset:
    id: str
    pixels: bytes
    parent: str | None = None

    @property
    def digest(self):
        return sha256(self.pixels).hexdigest()


@dataclass
class Session:
    generation: int = 0
    purposes: frozenset[str] = frozenset()
    current: str | None = None
    originals: dict[str, Asset] = field(default_factory=dict)
    pending: dict[str, str] = field(default_factory=dict)
    previews: dict[str, Asset] = field(default_factory=dict)


class FixtureIntake:
    def __init__(self):
        self._sessions = {}
        self._seq = count(1)

    def _id(self, family):
        return f"fixture:{family}:{next(self._seq)}"

    def _active(self, scope, required, generation):
        session = self._sessions.get(scope)
        if session is None or not required <= session.purposes:
            raise Denied("CONSENT_REQUIRED")
        if type(generation) is not int or generation != session.generation:
            raise Denied("STALE_CONSENT")
        return session

    def grant(self, scope, purposes):
        if (type(scope) is not tuple or len(scope) != 2
                or any(type(item) is not str or not item.startswith("fixture:") for item in scope)):
            raise Denied("SYNTHETIC_SCOPE_REQUIRED")
        selected = frozenset(purposes)
        if not selected or not selected <= PURPOSES:
            raise Denied("INVALID_PURPOSE")
        session = self._sessions.setdefault(scope, Session())
        session.generation += 1
        session.purposes = selected
        self._invalidate(session)
        return session.generation

    def revoke(self, scope, generation):
        session = self._active(scope, frozenset(), generation)
        session.generation += 1
        session.purposes = frozenset()
        self._invalidate(session)

    @staticmethod
    def _invalidate(session):
        session.current = None
        session.pending.clear()
        session.previews.clear()

    def _capture_pixels(self, fixture):
        return grid(fixture)

    def capture(self, scope, generation, fixture):
        session = self._active(scope, {CAPTURE}, generation)
        pixels = self._capture_pixels(fixture)
        self._invalidate(session)
        reason = quality(pixels)
        if reason:
            return {"state": "INPUT_INSUFFICIENT", "reason": reason,
                    "next_action": "RECAPTURE", "original_id": None}
        asset = Asset(self._id("original"), pixels)
        session.originals[asset.id] = asset
        session.current = asset.id
        return {"state": "FIXTURE_ACCEPTED", "original_id": asset.id, "sha256": asset.digest}

    def begin(self, scope, generation, original_id):
        session = self._active(scope, PURPOSES, generation)
        if original_id is None or session.current != original_id:
            raise Denied("NOT_CURRENT_ORIGINAL")
        ticket = self._id("ticket")
        session.pending[ticket] = original_id
        return ticket

    def _produce(self, source):
        # Default, cheap synthetic byte-change fixture.
        return bytes([source.pixels[0] + 1]) + source.pixels[1:]

    def finish(self, scope, generation, ticket):
        session = self._active(scope, PURPOSES, generation)
        if ticket not in session.pending:
            raise Denied("NO_CURRENT_TICKET")
        source_id = session.pending.pop(ticket)
        source = session.originals[source_id]
        pixels = self._produce(source)
        # Revalidate after computation and before saving a preview. This
        # in-memory sequence is not distributed or transactional enforcement.
        session = self._active(scope, PURPOSES, generation)
        if session.current != source_id:
            raise Denied("NOT_CURRENT_ORIGINAL")
        derived = Asset(self._id("preview"), pixels, parent=source.id)
        session.previews[derived.id] = derived
        return self.preview_metadata(scope, generation, derived.id)

    def preview_metadata(self, scope, generation, preview_id):
        session = self._active(scope, PURPOSES, generation)
        asset = session.previews.get(preview_id)
        if asset is None:
            raise Denied("PREVIEW_UNAVAILABLE")
        return {"state": "SYNTHETIC_PRIVATE_ONLY", "preview_id": asset.id,
                "derived_from": asset.parent, "sha256": asset.digest, "release_authorized": False}
