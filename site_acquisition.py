"""Use the same acquisition criterion during offline sampling and in the review queue."""

import numpy as np

import screen_search as base


def uncertainty(primary, secondary, limits, other_top):
    """Balance top-two ambiguity, secondary decisions and semantic disagreement.

    This is a ranking signal, not a calibrated error probability.
    """
    a = np.asarray(primary, dtype=float)
    b = np.asarray(secondary, dtype=float)
    cuts = np.asarray(limits, dtype=float)
    if (
        a.shape != (len(base.LABELS),)
        or b.shape != a.shape
        or cuts.shape != a.shape
        or not all(np.isfinite(u).all() for u in (a, b, cuts))
    ):
        raise ValueError("검토할 유형 점수를 확인하세요.")
    top = int(a.argmax())
    gap = np.sort(a)[-1] - np.sort(a)[-2]
    boundary = np.abs(b - cuts)
    boundary[top] = np.inf
    boundary[base.LABELS.index("기타")] = np.inf
    return float(
        np.clip(
            0.65 * np.exp(-gap / 0.11)
            + 0.2 * np.exp(-boundary.min() / 0.055)
            + 0.15 * (top != other_top),
            0,
            1,
        )
    )


def select(values, vectors, size, used=None):
    """Greedy diversity penalty among uncertain examples in a batch."""
    z = np.asarray(vectors, dtype=float)
    u = np.asarray(values, dtype=float)
    if (
        z.ndim != 2
        or u.shape != (len(z),)
        or not np.isfinite(u).all()
        or not np.allclose(np.linalg.norm(z, axis=1), 1, atol=1e-4)
    ):
        raise ValueError("검토 후보의 벡터와 점수를 확인하세요.")
    history = [] if used is None else list(used)
    if (
        size < 1
        or len(set(history)) != len(history)
        or any(i < 0 or i >= len(z) for i in history)
    ):
        raise ValueError("선택 개수와 이전 검토 대상을 확인하세요.")
    nearest = (z @ z[history].T).max(1) if history else np.zeros(len(z))
    result = []
    for _ in range(min(size, len(z) - len(history))):
        merit = u - 0.38 * nearest
        merit[nearest >= 0.975] = -np.inf
        if not np.isfinite(merit).any():
            break
        i = int(merit.argmax())
        result.append(i)
        nearest = np.maximum(nearest, z @ z[i])
    return result


def queue(c, limit=12):
    """Only current, completed, unreviewed local analyses. Never return text or features."""
    rows = c.execute(
        """SELECT r.id,json_extract(r.result,'$.learning.regions.uncertainty') score
        FROM web_runs r LEFT JOIN web_feedback f ON r.id=f.run_id
        WHERE r.regions=1 AND r.confirmed=0 AND f.run_id IS NULL AND r.status='done' AND json_valid(r.result)
        AND json_extract(r.result,'$.learning.regions.review')=1
        AND json_type(r.result,'$.learning.regions.uncertainty') IN ('integer','real')
        AND score BETWEEN 0 AND 1 ORDER BY score DESC,r.id DESC LIMIT ?""",
        (limit,),
    )
    return [{"id": i, "uncertainty": score} for i, score in rows]
