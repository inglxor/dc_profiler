import csv
import os
import tempfile
import unittest

from dc_profiler.knowledge import format_knowledge, load_knowledge, relevant_knowledge


class KnowledgeTests(unittest.TestCase):
    def test_load_and_match_knowledge(self):
        handle, path = tempfile.mkstemp(suffix=".csv")
        os.close(handle)
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as output:
                writer = csv.DictWriter(
                    output,
                    fieldnames=["term", "kind", "meaning", "concept", "aliases", "notes"],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "term": "a2",
                        "kind": "equipment_model",
                        "meaning": "Femobook 전동 그라인더",
                        "concept": "grinder",
                        "aliases": "페모북 a2|femobook a2",
                        "notes": "테스트",
                    }
                )
            entries = load_knowledge(path)
            matched = relevant_knowledge(entries, ["페모북 a2 분쇄도 질문"])
            self.assertEqual("a2", matched[0].term)
            self.assertIn("Femobook", format_knowledge(matched))
        finally:
            os.remove(path)


if __name__ == "__main__":
    unittest.main()
