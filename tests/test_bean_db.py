import csv
import os
import tempfile
import unittest

from dc_profiler.bean_db import count_rows, import_roasteries


class BeanDbTests(unittest.TestCase):
    def test_import_roasteries(self):
        db_handle, db_path = tempfile.mkstemp(suffix=".db")
        csv_handle, csv_path = tempfile.mkstemp(suffix=".csv")
        os.close(db_handle)
        os.close(csv_handle)
        try:
            with open(csv_path, "w", encoding="utf-8-sig", newline="") as output:
                writer = csv.DictWriter(
                    output,
                    fieldnames=[
                        "roastery_id",
                        "name",
                        "kind",
                        "aliases",
                        "website_url",
                        "shop_url",
                        "links_url",
                        "dc_nicknames",
                        "notes",
                    ],
                )
                writer.writeheader()
                writer.writerow(
                    {
                        "roastery_id": "mungstery",
                        "name": "믕스터리",
                        "kind": "roastery",
                        "aliases": "믕|mungstery",
                        "website_url": "https://mungstery.com/",
                        "shop_url": "https://mungmung.site/",
                        "links_url": "https://litt.ly/mungstery",
                        "dc_nicknames": "",
                        "notes": "테스트",
                    }
                )
            self.assertEqual(1, import_roasteries(db_path, csv_path))
            self.assertEqual(1, count_rows(db_path, "roasteries"))
        finally:
            os.remove(db_path)
            os.remove(csv_path)


if __name__ == "__main__":
    unittest.main()
