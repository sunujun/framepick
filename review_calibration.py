"""Frozen class-conditional review cutoffs for the full-resolution Qwen4 prompt.

Generated from earlier first-pass predictions with evaluation/fit_review.py.
No reference labels, URLs or cross-screen state are consulted at inference.
"""
from types import MappingProxyType

POLICY = "qwen4-class-conditional-v1"
CALIBRATION_SHA = "d4fbb601c640fa3473f072cd487f6b71916c7f6c32b2e5435e718f9294d3180f"
SAMPLES = 250
LIMITS = MappingProxyType({"도구": 0.9999, "랜딩": 0.999995})


def threshold(first, base):
    # Never suppress a review requested by the original score gate.
    return max(base, LIMITS.get(first, base))


def settings():
    return {
        "policy": POLICY,
        "calibration_sha256": CALIBRATION_SHA,
        "calibration_samples": SAMPLES,
        "calibration_limits": ", ".join(f"{k}={v}" for k, v in sorted(LIMITS.items())),
        "trigger": "score below class threshold or missing",
    }
