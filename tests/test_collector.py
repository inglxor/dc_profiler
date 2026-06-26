import unittest

from dc_profiler.collector import CoffeeGalleryCollector


class CollectorTests(unittest.TestCase):
    def test_extract_es_no(self):
        html = '<input type="hidden" id="e_s_n_o" name="e_s_n_o" value="abc123">'
        self.assertEqual("abc123", CoffeeGalleryCollector._extract_es_no(html))

    def test_comment_payload_is_normalized(self):
        collector = CoffeeGalleryCollector(delay=0)
        comment = collector._comment_from_payload(
            100,
            {
                "no": "55",
                "parent": "100",
                "user_id": "fixed_user",
                "name": "고닉",
                "ip": "",
                "reg_date": "06.26 12:00:00",
                "depth": "1",
                "memo": "20g<br>300ml 추천",
                "del_yn": "N",
                "is_delete": "0",
            },
        )
        self.assertEqual(55, comment.comment_id)
        self.assertEqual("20g 300ml 추천", comment.body)
        self.assertTrue(comment.author.is_fixed)


if __name__ == "__main__":
    unittest.main()
