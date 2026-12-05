"""Rehearse exactly one region and one feature on a consent-bound fixture."""
from PIL import Image, ImageChops, ImageDraw

from abc_foundation.eng04_visual_qa import inspect_visual_fidelity
from experiments.phase07_visual import fixture_intake as intake, hairline_proxies as proxies
from experiments.phase07_visual import locked_pixels as hard, visual_fixture_flow as flow

from .look_history import LookHistory

REGIONS = {"left": (12, 12, 17, 15), "right": (31, 12, 36, 15)}
GAINS = {"raise_red": 11, "lower_red": -11}


def _render(parent, region_mask, protected, gain):
    red, green, blue = parent.split()
    shifted = red.point(lambda n: max(0, min(255, n + gain)))
    return hard._composite(parent, Image.merge("RGB", (shifted, green, blue)),
                           region_mask, protected)


class SelectiveHistory(LookHistory):
    """Offline extension; assert exact constraints before adding a child."""

    def __init__(self, lab, scope, consent_generation, preview_id):
        if type(lab) is not flow.VisualFixtureIntake or lab._spec != ("swept", "mid", 3):
            raise intake.Denied("EXPECTED_SYNTHETIC_BASELINE")
        super().__init__(lab, scope, consent_generation, preview_id)

    def append(self, expected, preview_id):
        raise intake.Denied("USE_SCOPED_REFINEMENT")

    def refine(self, expected, region, feature):
        self._write(expected)
        if type(region) is not str or type(feature) is not str or region not in REGIONS or feature not in GAINS:
            raise intake.Denied("UNSUPPORTED_REGION_OR_FEATURE")

        lab = self._intake
        node = self._version(expected.active_id)
        session = lab._active(self._scope, intake.PURPOSES, self._consent)
        parent_asset = session.previews[node.preview_id]
        parent = Image.frombytes("RGB", hard.SIZE, parent_asset.pixels)
        _, _, allowed, protected = proxies.fixture("swept", "mid")
        mask = Image.new("L", hard.SIZE)
        ImageDraw.Draw(mask).rectangle(REGIONS[region], fill=255)
        if ImageChops.subtract(mask, allowed).getbbox() is not None:
            raise intake.Denied("REGION_OUTSIDE_ALLOWED_MASK")

        gain = GAINS[feature]
        out = _render(parent, mask, protected, gain)
        qa = inspect_visual_fidelity(before_bytes=hard._png(parent), after_bytes=hard._png(out),
                                     editable_mask_png=hard._png(mask),
                                     protected_face_mask_png=hard._png(protected))
        if (qa["visual_qa_status"] != "REQUIRES_REVIEW" or qa["failures"]
                or qa["execution_authorized"] is not False or qa["release_approved"] is not False):
            raise intake.Denied("REFINEMENT_QA_FAILED")
        before_bytes, after_bytes = parent.tobytes(), out.tobytes()
        for before, after, selected in zip(before_bytes[::3], after_bytes[::3], mask.tobytes()):
            if after != (max(0, min(255, before + gain)) if selected else before):
                raise intake.Denied("UNEXPECTED_FEATURE_CHANGE")
        if before_bytes[1::3] != after_bytes[1::3] or before_bytes[2::3] != after_bytes[2::3]:
            raise intake.Denied("UNEXPECTED_FEATURE_CHANGE")

        # Check consent and active version again before local in-memory storage.
        self._write(expected)
        session = lab._active(self._scope, intake.PURPOSES, self._consent)
        asset = intake.Asset(lab._id("preview"), after_bytes, parent=node.original_id)
        session.previews[asset.id] = asset
        try:
            return self._append(expected, asset.id, changes=((region + ".red_gain", gain),))
        except intake.Denied:
            session.previews.pop(asset.id, None)
            raise
