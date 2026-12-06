"""Offline ENG-12 prototype using private, consent-checked fixture previews."""
from dataclasses import dataclass, field

from experiments.phase07_visual.fixture_intake import Denied


@dataclass(frozen=True)
class Version:
    id: int
    parent_id: int | None
    original_id: str
    preview_id: str
    preview_sha256: str
    changes: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class Checkpoint:
    generation: int
    active_id: int
    selected_id: int | None
    _history_identity: object = field(repr=False)


class LookHistory:
    """A consent-bound in-memory DAG and monotonic pointer revision."""

    def __init__(self, intake, scope, consent_generation, preview_id):
        self._intake = intake
        self._scope = scope
        self._consent = consent_generation
        first = self._metadata(preview_id)
        self._original = first["derived_from"]
        self._nodes = {1: Version(1, None, self._original, preview_id, first["sha256"])}
        self._active = 1
        self._selected = None
        self._generation = 0
        self._identity = object()

    def _metadata(self, preview_id):
        meta = self._intake.preview_metadata(self._scope, self._consent, preview_id)
        if meta["state"] != "SYNTHETIC_PRIVATE_ONLY" or meta["release_authorized"] is not False:
            raise Denied("UNREVIEWABLE_PREVIEW")
        return meta

    def _version(self, version_id):
        if type(version_id) is not int or version_id not in self._nodes:
            raise Denied("UNKNOWN_VERSION")
        node = self._nodes[version_id]
        meta = self._metadata(node.preview_id)
        if meta["derived_from"] != node.original_id or meta["sha256"] != node.preview_sha256:
            raise Denied("PREVIEW_MISMATCH")
        return node

    def checkpoint(self):
        self._version(self._active)
        return Checkpoint(self._generation, self._active, self._selected, self._identity)

    def _write(self, expected):
        current = self.checkpoint()
        if type(expected) is not Checkpoint or expected != current:
            raise Denied("STALE_VERSION")
        if self._selected is not None:
            raise Denied("SELECTED_VERSION_LOCKED")

    def append(self, expected, preview_id):
        return self._append(expected, preview_id)

    def _append(self, expected, preview_id, *, changes=()):
        self._write(expected)
        meta = self._metadata(preview_id)
        if meta["derived_from"] != self._original:
            raise Denied("DIFFERENT_ORIGINAL")
        if any(n.preview_id == preview_id for n in self._nodes.values()):
            raise Denied("PREVIEW_ALREADY_VERSIONED")
        version = Version(len(self._nodes) + 1, self._active, self._original,
                          preview_id, meta["sha256"], changes)
        self._nodes[version.id] = version
        self._active = version.id
        self._generation += 1
        return version

    def compare(self, left_id, right_id):
        left, right = self._version(left_id), self._version(right_id)
        if left.original_id != right.original_id:
            raise Denied("DIFFERENT_ORIGINAL")
        return left, right

    def revert(self, expected, target_id):
        self._write(expected)
        self._active = self._version(target_id).id
        self._generation += 1
        return self.checkpoint()

    def lock(self, expected):
        self._write(expected)
        self._selected = self._active
        self._generation += 1
        return self.checkpoint()

    def versions(self):
        return tuple(self._version(id_) for id_ in self._nodes)
