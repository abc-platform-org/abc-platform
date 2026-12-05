"""Exercise source-bound soft-edge rendering under the offline consent flow."""
from PIL import Image

from abc_foundation.eng04_visual_qa import inspect_visual_fidelity

from . import fixture_intake as intake, hairline_proxies as proxies
from . import locked_pixels as hard, soft_edge as soft


class VisualFixtureIntake(intake.FixtureIntake):
    """Internally generates one pinned visual fixture; no ability to import photos."""

    def __init__(self, shape="swept", light="mid", width=3):
        if shape not in proxies.POLYGONS or light not in proxies.LIGHT:
            raise intake.Denied("SYNTHETIC_FIXTURE_REQUIRED")
        if type(width) is not int or width not in proxies.WIDTHS:
            raise intake.Denied("UNSUPPORTED_SOFT_EDGE_WIDTH")
        super().__init__()
        self._spec = (shape, light, width)

    def _capture_pixels(self, fixture):
        if fixture != "visual":
            return super()._capture_pixels(fixture)
        shape, light, _ = self._spec
        source, _, _, _ = proxies.fixture(shape, light)
        return source.tobytes()

    def _produce(self, source):
        shape, light, width = self._spec
        expected, candidate, mask, protected = proxies.fixture(shape, light)
        if source.pixels != expected.tobytes():
            raise intake.Denied("VISUAL_SOURCE_MISMATCH")
        original = Image.frombytes("RGB", hard.SIZE, source.pixels)
        output, _ = soft._composite(original, candidate, mask, protected, width)
        qa = inspect_visual_fidelity(before_bytes=hard._png(original), after_bytes=hard._png(output),
                                     editable_mask_png=hard._png(mask),
                                     protected_face_mask_png=hard._png(protected))
        if (qa["visual_qa_status"] != "REQUIRES_REVIEW" or qa["failures"]
                or qa["release_approved"] is not False or qa["execution_authorized"] is not False):
            raise intake.Denied("VISUAL_QA_FAILED")
        return output.tobytes()
