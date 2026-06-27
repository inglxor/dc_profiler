import csv
import os
import tempfile
import unittest

from dc_profiler.llm_judge import (
    LocalJudgeClient,
    build_judge_prompt,
    collect_term_contexts,
    infer_terms_csv,
    judge_review_csv,
    normalize_judgement,
    normalize_term_judgement,
    parse_json_object,
    should_infer_term,
    terms_from_row,
)


class FakeJudgeClient(LocalJudgeClient):
    def __init__(self):
        pass

    def judge(self, row):
        return {
            "llm_label": "useful",
            "llm_confidence": "0.80",
            "llm_should_notify": "True",
            "llm_reason": "테스트 판단",
            "llm_unknown_terms": "오드2",
        }

    def infer_term(self, term, contexts):
        return {
            "llm_meaning_guess": "Fellow Ode Gen 2 그라인더",
            "llm_concept_guess": "grinder",
            "llm_confidence": "0.80",
            "llm_evidence": "분쇄도 문맥에서 등장",
            "llm_needs_user_confirmation": "True",
        }


class LlmJudgeTests(unittest.TestCase):
    def test_parse_json_object_from_extra_text(self):
        result = parse_json_object('설명\n{"label":"noise","confidence":0.3}\n끝')
        self.assertEqual("noise", result["label"])

    def test_normalize_judgement(self):
        result = normalize_judgement(
            {
                "label": "USEFUL",
                "confidence": 2,
                "should_notify": True,
                "reason": "좋음",
                "unknown_terms": ["오드2", "핑까"],
            }
        )
        self.assertEqual("useful", result["llm_label"])
        self.assertEqual("1.00", result["llm_confidence"])
        self.assertEqual("오드2|핑까", result["llm_unknown_terms"])

    def test_normalize_term_judgement(self):
        result = normalize_term_judgement(
            {
                "meaning_guess": "Fellow Ode Gen 2",
                "concept_guess": "grinder",
                "confidence": 0.7,
                "evidence": "분쇄도 문맥",
                "needs_user_confirmation": True,
            }
        )
        self.assertEqual("Fellow Ode Gen 2", result["llm_meaning_guess"])
        self.assertEqual("grinder", result["llm_concept_guess"])

    def test_build_judge_prompt_contains_json_example(self):
        prompt = build_judge_prompt(
            {"post_id": "1", "title": "테스트", "body_excerpt": "본문 정보"}
        )
        self.assertIn('"label"', prompt)
        self.assertIn("post_id: 1", prompt)
        self.assertIn("body_excerpt: 본문 정보", prompt)

    def test_judge_review_csv_writes_llm_fields(self):
        handle, input_path = tempfile.mkstemp(suffix=".csv")
        os.close(handle)
        output_path = input_path + ".out"
        try:
            with open(input_path, "w", encoding="utf-8-sig", newline="") as output:
                writer = csv.DictWriter(output, fieldnames=["post_id", "title"])
                writer.writeheader()
                writer.writerow({"post_id": "1", "title": "오드2 질문"})
            count = judge_review_csv(input_path, output_path, FakeJudgeClient(), limit=1)
            self.assertEqual(1, count)
            with open(output_path, encoding="utf-8-sig", newline="") as source:
                row = next(csv.DictReader(source))
            self.assertEqual("useful", row["llm_label"])
            self.assertEqual("오드2", row["llm_unknown_terms"])
        finally:
            os.remove(input_path)
            if os.path.exists(output_path):
                os.remove(output_path)

    def test_terms_from_row_uses_candidate_and_unknown_terms(self):
        terms = terms_from_row(
            {"candidate_terms": "오드2|핑까", "llm_unknown_terms": "상롱수프"}
        )
        self.assertEqual(["오드2", "핑까", "상롱수프"], terms)

    def test_terms_from_row_skips_common_origins_and_numbers(self):
        terms = terms_from_row(
            {"candidate_terms": "콜롬비아|6.11|오드2", "llm_unknown_terms": ""}
        )
        self.assertEqual(["오드2"], terms)

    def test_should_infer_term_skips_measurements(self):
        self.assertFalse(should_infer_term("93도"))
        self.assertTrue(should_infer_term("상롱수프"))

    def test_collect_term_contexts_groups_rows(self):
        contexts = collect_term_contexts(
            [
                {"post_id": "1", "title": "오드2 질문", "candidate_terms": "오드2"},
                {"post_id": "2", "title": "오드2 분쇄도", "candidate_terms": "오드2"},
            ]
        )
        self.assertEqual(2, len(contexts["오드2"]))

    def test_infer_terms_csv_writes_term_review(self):
        handle, input_path = tempfile.mkstemp(suffix=".csv")
        os.close(handle)
        output_path = input_path + ".terms"
        try:
            with open(input_path, "w", encoding="utf-8-sig", newline="") as output:
                writer = csv.DictWriter(
                    output,
                    fieldnames=["post_id", "title", "candidate_terms", "llm_unknown_terms"],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "post_id": "1",
                        "title": "오드2 분쇄도",
                        "candidate_terms": "오드2",
                        "llm_unknown_terms": "",
                    }
                )
            count = infer_terms_csv(input_path, output_path, FakeJudgeClient(), limit=1)
            self.assertEqual(1, count)
            with open(output_path, encoding="utf-8-sig", newline="") as source:
                row = next(csv.DictReader(source))
            self.assertEqual("오드2", row["term"])
            self.assertEqual("grinder", row["llm_concept_guess"])
        finally:
            os.remove(input_path)
            if os.path.exists(output_path):
                os.remove(output_path)


if __name__ == "__main__":
    unittest.main()
