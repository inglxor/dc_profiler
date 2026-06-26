from collections import defaultdict
from typing import Dict, Iterable, List

from .models import Analysis, Post


def rank_for(score: float, samples: int) -> str:
    if samples < 3:
        return "unranked"
    if score >= 70:
        return "A"
    if score >= 55:
        return "B"
    if score >= 40:
        return "C"
    return "D"


def build_author_profiles(
    posts: Iterable[Post], analyses: Dict[int, Analysis]
) -> List[Dict]:
    authors = defaultdict(
        lambda: {
            "nickname": "",
            "user_id": "",
            "samples": 0,
            "information_posts": 0,
            "score_total": 0.0,
            "topics": defaultdict(int),
            "evidence": [],
        }
    )

    for post in posts:
        if not post.author.is_fixed or not post.author.user_id:
            continue
        if post.content_status != "hydrated":
            continue
        # 운영 공지는 관리자가 작성했다는 이유만으로 정보 기여 표본이 되어서는 안 된다.
        if "공지" in post.category:
            continue
        analysis = analyses.get(post.post_id)
        if analysis is None:
            continue
        profile = authors[post.author.user_id]
        profile["nickname"] = post.author.nickname
        profile["user_id"] = post.author.user_id
        profile["samples"] += 1
        profile["score_total"] += analysis.information_score
        if analysis.is_information:
            profile["information_posts"] += 1
            profile["evidence"].append(
                {
                    "post_id": post.post_id,
                    "title": post.title,
                    "score": analysis.information_score,
                    "topics": analysis.topics,
                }
            )
        for topic in analysis.topics:
            profile["topics"][topic] += 1

    result = []
    for profile in authors.values():
        samples = profile["samples"]
        average = round(profile["score_total"] / samples, 1) if samples else 0.0
        result.append(
            {
                "nickname": profile["nickname"],
                "user_id": profile["user_id"],
                "samples": samples,
                "information_posts": profile["information_posts"],
                "average_score": average,
                "rank": rank_for(average, samples),
                "topic_tags": sorted(
                    profile["topics"],
                    key=profile["topics"].get,
                    reverse=True,
                ),
                "evidence": sorted(
                    profile["evidence"],
                    key=lambda item: item["score"],
                    reverse=True,
                )[:5],
            }
        )
    return sorted(
        result,
        key=lambda item: (item["rank"] == "unranked", -item["average_score"]),
    )
