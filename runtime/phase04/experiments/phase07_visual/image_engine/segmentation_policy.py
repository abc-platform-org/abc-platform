"""Experimental dual-model agreement policy; agreement is not independent validation."""
import numpy as np

def fuse_masks(binary, classes):
    """Return diagnostics plus gated canonical buffers, never an image."""
    if (binary.ndim != 3 or classes.ndim != 3 or binary.shape[0] != 2
            or classes.shape[0] != 6 or binary.shape[1:] != classes.shape[1:]):
        raise ValueError("model output shape mismatch")
    for mask in (binary, classes):
        if not np.isfinite(mask).all() or np.min(mask) < 0 or np.max(mask) > 1:
            raise ValueError("invalid model probability")
    hair_a = binary[1] >= .55
    hair_b = classes[1] >= .55
    union = int(np.count_nonzero(hair_a | hair_b))
    both = hair_a & hair_b
    agreement = int(both.sum()) / union if union else 0
    # Predicted categorical locks are provisional. They cannot substitute for
    # binding independent, approved locks to the original in the final host.
    protected = (np.max(classes[[2, 3, 4, 5]], axis=0) >= .25) | (classes[0] >= .55)
    support = both & ~protected
    count = int(support.sum())
    report = {"agreement_iou": round(agreement, 4), "proposal_pixels": count}
    if count < 96 or agreement < .82 or count > support.size * .65:
        return report | {"reason": "MODEL_REGION_NOT_QUALIFIED"}, None
    # Soft matte uses the weaker of the two scores. Ambiguous pixels remain unchanged.
    strength = np.clip((np.minimum(binary[1], classes[1]) - .50) / .40, 0, 1)
    matte = np.where(support, np.rint(strength * 255), 0).astype(np.uint8)
    confidence = np.where(support, 255, 0).astype(np.uint8)
    return report | {"reason": "PROPOSAL_REVIEW_ONLY"}, {
        "matte": matte, "support": support.astype(np.uint8),
        "locked": protected.astype(np.uint8), "confidence": confidence
    }
