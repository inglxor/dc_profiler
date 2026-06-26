import argparse
import json
import os
from typing import Dict, List

from .analyzer import analyze_post
from .collector import CoffeeGalleryCollector, write_jsonl
from .models import Analysis, Author, Post
from .profiler import build_author_profiles


def post_from_dict(data: Dict) -> Post:
    author = Author(**data.pop("author"))
    return Post(author=author, **data)


def read_posts(path: str) -> List[Post]:
    posts = []
    with open(path, encoding="utf-8") as source:
        for line in source:
            if line.strip():
                posts.append(post_from_dict(json.loads(line)))
    return posts


def collect_command(args) -> None:
    directory = os.path.dirname(args.output)
    if directory:
        os.makedirs(directory, exist_ok=True)
    collector = CoffeeGalleryCollector(delay=args.delay)
    count = write_jsonl(
        collector.collect(
            pages=args.pages,
            limit=args.limit,
            include_notices=args.include_notices,
        ),
        args.output,
    )
    print("%d posts written to %s" % (count, args.output))


def analyze_command(args) -> None:
    posts = read_posts(args.path)
    analyses: Dict[int, Analysis] = {
        post.post_id: analyze_post(post, threshold=args.threshold) for post in posts
    }
    selected = sorted(
        (analysis for analysis in analyses.values() if analysis.is_information),
        key=lambda item: item.information_score,
        reverse=True,
    )

    print("information posts: %d / %d" % (len(selected), len(posts)))
    for analysis in selected[: args.top]:
        post = next(item for item in posts if item.post_id == analysis.post_id)
        print(
            "[%5.1f] %s | %s | %s"
            % (
                analysis.information_score,
                post.category or "-",
                post.title,
                ", ".join(analysis.topics) or "untagged",
            )
        )

    profiles = build_author_profiles(posts, analyses)
    ranked = [profile for profile in profiles if profile["rank"] != "unranked"]
    if ranked:
        print("\nranked fixed users")
        for profile in ranked[: args.top]:
            print(
                "[%s/%5.1f] %s (%s) samples=%d tags=%s"
                % (
                    profile["rank"],
                    profile["average_score"],
                    profile["nickname"],
                    profile["user_id"],
                    profile["samples"],
                    ",".join(profile["topic_tags"]) or "-",
                )
            )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dc-profiler")
    commands = parser.add_subparsers(dest="command")
    commands.required = True

    collect = commands.add_parser("collect")
    collect.add_argument("--pages", type=int, default=1)
    collect.add_argument("--limit", type=int)
    collect.add_argument("--delay", type=float, default=1.2)
    collect.add_argument("--output", default="data/recent.jsonl")
    collect.add_argument("--include-notices", action="store_true")
    collect.set_defaults(func=collect_command)

    analyze = commands.add_parser("analyze")
    analyze.add_argument("path")
    analyze.add_argument("--threshold", type=float, default=30.0)
    analyze.add_argument("--top", type=int, default=20)
    analyze.set_defaults(func=analyze_command)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
