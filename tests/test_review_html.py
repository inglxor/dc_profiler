import os
import tempfile
import unittest

from dc_profiler.review_html import write_review_html


class ReviewHtmlTests(unittest.TestCase):
    def test_writes_embedded_review_page(self):
        with tempfile.TemporaryDirectory() as directory:
            source = os.path.join(directory, "review.csv")
            output = os.path.join(directory, "review.html")
            with open(source, "w", encoding="utf-8-sig", newline="") as file:
                file.write(
                    "post_id,title,body_excerpt,llm_label\r\n"
                    "1,테스트,본문,useful\r\n"
                )
            count = write_review_html(source, output)
            self.assertEqual(1, count)
            with open(output, encoding="utf-8") as file:
                document = file.read()
            self.assertIn("DC Coffee Human Review", document)
            self.assertIn('"post_id": "1"', document)
            self.assertIn("검수 CSV 내려받기", document)


if __name__ == "__main__":
    unittest.main()
