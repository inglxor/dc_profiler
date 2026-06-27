import csv
import os
import tempfile
import unittest

from dc_profiler.analyzer import analyze_post
from dc_profiler.models import Post
from dc_profiler.review import (
    ambiguity_reasons,
    candidate_terms,
    content_excerpt,
    evaluate_review,
    stratified_sample,
)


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

    def test_evaluation_can_use_llm_prediction(self):
        handle, path = tempfile.mkstemp(suffix=".csv")
        os.close(handle)
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as output:
                writer = csv.DictWriter(
                    output, fieldnames=["label", "post_id", "score", "llm_label"]
                )
                writer.writeheader()
                writer.writerows(
                    [
                        {"label": "useful", "post_id": 1, "score": 0, "llm_label": "useful"},
                        {"label": "noise", "post_id": 2, "score": 100, "llm_label": "noise"},
                    ]
                )
            result = evaluate_review(path, threshold=30, prediction="llm")
            self.assertEqual(
                (1, 0, 1, 0),
                tuple(result[key] for key in ("tp", "fp", "tn", "fn")),
            )
        finally:
            os.remove(path)

    def test_ambiguous_reasons_include_discussion_questions(self):
        post = Post(
            post_id=1,
            title="상롱수프 질문",
            url="https://example.test/1",
            category="질문",
            body="이거 뭐임?",
            comment_count=5,
            content_status="hydrated",
        )
        analysis = analyze_post(post)
        reasons = ambiguity_reasons(post, analysis, low=15, high=45, threshold=30)
        self.assertIn("question_with_discussion", reasons)
        self.assertIn("unknown_terms", reasons)

    def test_candidate_terms_surface_unknown_slang(self):
        post = Post(
            post_id=2,
            title="상롱수프 v0.1 테스트",
            url="https://example.test/2",
            category="잡담",
            body="상온옥소콜 변형 같음",
        )
        terms = candidate_terms(post, analyze_post(post))
        self.assertIn("상롱수프", terms)

    def test_content_excerpt_truncates_long_body(self):
        excerpt = content_excerpt("가" * 20, limit=10)
        self.assertEqual("가" * 10 + "…", excerpt)


if __name__ == "__main__":
    unittest.main()
