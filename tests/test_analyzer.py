import unittest
from datetime import datetime

from dc_profiler.analyzer import analyze_post, clean_for_display
from dc_profiler.collector import parse_created_at
from dc_profiler.models import Author, Post
from dc_profiler.profiler import build_author_profiles


class AnalyzerTests(unittest.TestCase):
    def test_dc_timestamp_is_parsed(self):
        self.assertEqual(
            datetime(2026, 6, 26, 9, 12, 6),
            parse_created_at("2026-06-26 09:12:06"),
        )

    def test_aliases_and_recipe_signals_are_preserved(self):
        post = Post(
            post_id=1,
            title="에프콜 레시피 비교",
            url="https://example.test/1",
            category="레시피",
            body="원두 20g, 물 300ml, 93도. 분쇄도 20클릭으로 두 번 실험함.",
        )
        result = analyze_post(post)
        self.assertIn("aeropress_percolation", result.concepts)
        self.assertIn("recipe", result.topics)
        self.assertTrue(result.is_information)

    def test_profanity_is_masked_but_sentence_remains(self):
        cleaned = clean_for_display("시발 옥소는 20g 넣으면 잘 내려감 - dc official App")
        self.assertNotIn("시발", cleaned)
        self.assertIn("옥소", cleaned)
        self.assertIn("20g", cleaned)

    def test_author_rank_requires_three_samples(self):
        author = Author(nickname="커피인", user_id="coffee_user", is_fixed=True)
        posts = [
            Post(
                post_id=index,
                title="장비 비교",
                url="https://example.test/%d" % index,
                category="정보",
                body="그라인더 버 비교 실험 결과 20g, 93도, 40초",
                content_status="hydrated",
                author=author,
            )
            for index in range(1, 4)
        ]
        analyses = {post.post_id: analyze_post(post) for post in posts}
        profiles = build_author_profiles(posts, analyses)
        self.assertEqual(1, len(profiles))
        self.assertNotEqual("unranked", profiles[0]["rank"])

    def test_notices_do_not_affect_author_rank(self):
        author = Author(nickname="관리자", user_id="manager", is_fixed=True)
        post = Post(
            post_id=10,
            title="정보 모음",
            url="https://example.test/10",
            category="공지",
            body="그라인더와 드리퍼 정보가 아주 많이 정리된 공지",
            content_status="hydrated",
            author=author,
        )
        analyses = {post.post_id: analyze_post(post)}
        self.assertEqual([], build_author_profiles([post], analyses))


if __name__ == "__main__":
    unittest.main()
