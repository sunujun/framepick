from collections import Counter
from unittest import TestCase

from evaluation.verify_visual_cases import PHASES, load, summarize


class VisualStudyTest(TestCase):
    def test_project_splits_and_outcomes(self):
        rows = load()
        self.assertEqual(len({r["project"] for r in rows}), 11)
        for split, n, scores in [
            ("holdout", 12, [19, 22, 24]),
            ("blind", 2, [2, 2, 4]),
            ("development", 12, [18, 24, 24]),
            ("real", 2, [2, 4, 4]),
        ]:
            group = [r for r in rows if r["split"] == split]
            self.assertEqual(
                Counter(r["truth"] for r in group), {"data": n, "design": n}
            )
            self.assertEqual([summarize(group, p)["correct"] for p in PHASES], scores)
        for phase, totals in zip(
            PHASES, [(15, 11, 0, 4, 37), (22, 21, 1, 0, 45), (26, 25, 1, 0, 49)]
        ):
            stats = summarize(rows, phase)
            self.assertEqual(stats["applied_to_data"], 0)
            self.assertEqual(
                tuple(
                    stats[k]
                    for k in ("applied", "fixed", "partial", "worse", "all_match")
                ),
                totals,
            )
