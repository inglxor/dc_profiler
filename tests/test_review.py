import csv
import os
import tempfile
import unittest

from dc_profiler.review import evaluate_review, stratified_sample


class ReviewTests(unittest.TestCase):
    def test_stratified_sample_covers_score_ranges(self):
        rows = [
            {"post_id": index, "score": score, "created_at": ""}
            for index, score in enumerate([5, 6, 15, 16, 55, 56, 95, 96])
        ]
        sample = stratified_sample(rows, 4)
        self.assertEqual({0, 10, 50, 90}, {int(float(row["score"]) // 10) * 10 for row in sample})

    def test_evaluation_metrics(self):
        handle, path = tempfile.mkstemp(suffix=".csv")
        os.close(handle)
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as output:
                writer = csv.DictWriter(output, fieldnames=["label", "post_id", "score"])
                writer.writeheader()
                writer.writerows(
                    [
                        {"label": "useful", "post_id": 1, "score": 50},
                        {"label": "noise", "post_id": 2, "score": 40},
                        {"label": "noise", "post_id": 3, "score": 10},
                        {"label": "useful", "post_id": 4, "score": 20},
                    ]
                )
            result = evaluate_review(path, threshold=30)
            self.assertEqual((1, 1, 1, 1), tuple(result[key] for key in ("tp", "fp", "tn", "fn")))
            self.assertEqual(0.5, result["f1"])
        finally:
            os.remove(path)


if __name__ == "__main__":
    unittest.main()
