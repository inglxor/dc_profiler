import argparse
import json
import os
from datetime import datetime, timedelta
from typing import Dict, List

from .analyzer import analyze_post
from .collector import CoffeeGalleryCollector, merge_jsonl, read_jsonl_map, write_jsonl
from .lexicon import concept_matches, topic_matches
from .llm_judge import LocalJudgeClient, infer_terms_csv, judge_review_csv
from .models import Analysis, Author, Comment, Post
from .profiler import build_author_profiles
from .review import evaluate_review, write_ambiguous_review_csv, write_review_csv
from .review_html import write_review_html


def post_from_dict(data: Dict) -> Post:
    data = dict(data)
    author = Author(**data.pop("author"))
    comments = []
    for item in data.pop("comments", []):
        item = dict(item)
        comment_author = Author(**item.pop("author"))
        comments.append(Comment(author=comment_author, **item))
    return Post(author=author, comments=comments, **data)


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
    if args.days:
        since = datetime.now() - timedelta(days=args.days)
        existing = read_jsonl_map(args.output) if args.incremental else {}
        if not args.incremental and os.path.exists(args.output):
            os.remove(args.output)
        result = merge_jsonl(
            collector.collect_since(
                since=since,
                max_pages=args.max_pages,
                limit=args.limit,
                include_notices=args.include_notices,
                known_ids=set(existing),
                hydrate=not args.metadata_only,
                include_comments=args.comments,
            ),
            args.output,
        )
        print(
            "%d new posts, %d total in %s (since %s)"
            % (result["new"], result["total"], args.output, since.strftime("%Y-%m-%d %H:%M"))
        )
    else:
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
    hydrated_count = sum(post.content_status == "hydrated" for post in posts)
    analyses: Dict[int, Analysis] = {
        post.post_id: analyze_post(post, threshold=args.threshold) for post in posts
    }
    selected = sorted(
        (analysis for analysis in analyses.values() if analysis.is_information),
        key=lambda item: item.information_score,
        reverse=True,
    )

    print(
        "information posts: %d / %d | hydrated: %d / %d"
        % (len(selected), len(posts), hydrated_count, len(posts))
    )
    for analysis in selected[: args.top]:
        post = next(item for item in posts if item.post_id == analysis.post_id)
        cleaned_title = analyze_post(
            Post(
                post_id=post.post_id,
                title=post.title,
                url=post.url,
            )
        ).cleaned_text
        print(
            "[%5.1f] %s | %s | %s"
            % (
                analysis.information_score,
                post.category or "-",
                cleaned_title,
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


def hydration_priority(post: Post) -> float:
    score = 0.0
    compact_category = post.category.replace(" ", "")
    if any(
        term in compact_category
        for term in ("정보", "레시피", "원두후", "장비", "후기")
    ):
        score += 100
    if topic_matches(post.title):
        score += 35
    _, concepts = concept_matches(post.title)
    if concepts:
        score += 35
    score += min(30, post.recommendations * 2)
    score += min(20, post.comment_count)
    # 제목 단서가 없는 정보 글의 누락률을 측정하기 위한 결정적 대조군.
    if post.post_id % 10 == 0:
        score += 25
    return score


def hydrate_command(args) -> None:
    posts = read_posts(args.path)
    pending = [post for post in posts if post.content_status != "hydrated"]
    pending.sort(
        key=lambda post: (hydration_priority(post), post.created_at, post.post_id),
        reverse=True,
    )
    if args.limit:
        pending = pending[: args.limit]

    collector = CoffeeGalleryCollector(delay=args.delay)
    hydrated = []
    for index, post in enumerate(pending, start=1):
        if args.comments:
            hydrated.append(
                collector.hydrate_post_with_comments(
                    post,
                    max_comment_pages=args.max_comment_pages,
                )
            )
        else:
            hydrated.append(collector.hydrate_post(post))
        if index % 25 == 0:
            print("hydrated %d / %d" % (index, len(pending)))
    result = merge_jsonl(hydrated, args.path)
    print("hydrated %d posts; %d total in %s" % (len(hydrated), result["total"], args.path))


def review_command(args) -> None:
    posts = [
        post
        for post in read_posts(args.path)
        if args.include_metadata or post.content_status == "hydrated"
    ]
    analyses = {
        post.post_id: analyze_post(post, threshold=args.threshold) for post in posts
    }
    count = write_review_csv(posts, analyses, args.output, sample_size=args.sample_size)
    print("%d review rows written to %s" % (count, args.output))


def review_ambiguous_command(args) -> None:
    posts = [
        post
        for post in read_posts(args.path)
        if args.include_metadata or post.content_status == "hydrated"
    ]
    analyses = {
        post.post_id: analyze_post(post, threshold=args.threshold) for post in posts
    }
    count = write_ambiguous_review_csv(
        posts,
        analyses,
        args.output,
        limit=args.limit,
        low=args.low,
        high=args.high,
        threshold=args.threshold,
    )
    print("%d ambiguous review rows written to %s" % (count, args.output))


def evaluate_command(args) -> None:
    result = evaluate_review(args.path, args.threshold, prediction=args.prediction)
    print(
        "labeled=%d unsure=%d unlabeled=%d | precision=%.3f recall=%.3f f1=%.3f"
        % (
            result["tp"] + result["fp"] + result["tn"] + result["fn"],
            result["unsure"],
            result["unlabeled"],
            result["precision"],
            result["recall"],
            result["f1"],
        )
    )
    print("tp={tp} fp={fp} tn={tn} fn={fn}".format(**result))


def review_html_command(args) -> None:
    count = write_review_html(args.path, args.output)
    print("%d review rows written to %s" % (count, args.output))


def judge_local_command(args) -> None:
    client = LocalJudgeClient(
        model=args.model,
        endpoint=args.endpoint,
        api_format=args.api_format,
        timeout=args.timeout,
        knowledge_path=args.knowledge,
    )
    count = judge_review_csv(
        input_path=args.path,
        output_path=args.output,
        client=client,
        limit=args.limit,
        overwrite=args.overwrite,
    )
    print("%d rows judged with %s; written to %s" % (count, args.model, args.output))


def terms_local_command(args) -> None:
    client = LocalJudgeClient(
        model=args.model,
        endpoint=args.endpoint,
        api_format=args.api_format,
        timeout=args.timeout,
        knowledge_path=args.knowledge,
    )
    count = infer_terms_csv(
        input_path=args.path,
        output_path=args.output,
        client=client,
        limit=args.limit,
        contexts_per_term=args.contexts_per_term,
        min_count=args.min_count,
        overwrite=args.overwrite,
    )
    print("%d terms inferred with %s; written to %s" % (count, args.model, args.output))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dc-profiler")
    commands = parser.add_subparsers(dest="command")
    commands.required = True

    collect = commands.add_parser("collect")
    collect.add_argument("--pages", type=int, default=1)
    collect.add_argument("--days", type=float)
    collect.add_argument("--max-pages", type=int, default=200)
    collect.add_argument("--limit", type=int)
    collect.add_argument("--delay", type=float, default=1.2)
    collect.add_argument("--output", default="data/recent.jsonl")
    collect.add_argument("--include-notices", action="store_true")
    collect.add_argument(
        "--metadata-only",
        action="store_true",
        help="collect list metadata without requesting each article body",
    )
    collect.add_argument(
        "--comments",
        action="store_true",
        help="when hydrating during collection, fetch comments too",
    )
    collect.set_defaults(incremental=True)
    collect.add_argument(
        "--no-incremental",
        action="store_false",
        dest="incremental",
        help="ignore known IDs and rebuild the output file",
    )
    collect.set_defaults(func=collect_command)

    hydrate = commands.add_parser("hydrate")
    hydrate.add_argument("path")
    hydrate.add_argument("--limit", type=int, default=300)
    hydrate.add_argument("--delay", type=float, default=0.8)
    hydrate.add_argument(
        "--comments",
        action="store_true",
        help="also fetch article comments and include them in scoring/review",
    )
    hydrate.add_argument("--max-comment-pages", type=int, default=20)
    hydrate.set_defaults(func=hydrate_command)

    analyze = commands.add_parser("analyze")
    analyze.add_argument("path")
    analyze.add_argument("--threshold", type=float, default=30.0)
    analyze.add_argument("--top", type=int, default=20)
    analyze.set_defaults(func=analyze_command)

    review = commands.add_parser("review")
    review.add_argument("path")
    review.add_argument("--output", default="data/review.csv")
    review.add_argument("--threshold", type=float, default=30.0)
    review.add_argument("--include-metadata", action="store_true")
    review.add_argument(
        "--sample-size",
        type=int,
        default=0,
        help="create a deterministic score-stratified sample; 0 keeps all rows",
    )
    review.set_defaults(func=review_command)

    review_ambiguous = commands.add_parser("review-ambiguous")
    review_ambiguous.add_argument("path")
    review_ambiguous.add_argument("--output", default="data/ambiguous-review.csv")
    review_ambiguous.add_argument("--threshold", type=float, default=30.0)
    review_ambiguous.add_argument("--low", type=float, default=15.0)
    review_ambiguous.add_argument("--high", type=float, default=45.0)
    review_ambiguous.add_argument("--limit", type=int, default=120)
    review_ambiguous.add_argument("--include-metadata", action="store_true")
    review_ambiguous.set_defaults(func=review_ambiguous_command)

    evaluate = commands.add_parser("evaluate")
    evaluate.add_argument("path")
    evaluate.add_argument("--threshold", type=float, default=30.0)
    evaluate.add_argument(
        "--prediction",
        choices=("score", "llm"),
        default="score",
        help="compare human labels with the rule score or llm_label",
    )
    evaluate.set_defaults(func=evaluate_command)

    review_html = commands.add_parser("review-html")
    review_html.add_argument("path")
    review_html.add_argument("--output", default="data/human-review.html")
    review_html.set_defaults(func=review_html_command)

    judge_local = commands.add_parser("judge-local")
    judge_local.add_argument("path")
    judge_local.add_argument("--output", default="data/ambiguous-review-judged.csv")
    judge_local.add_argument("--model", default="gemma4:e4b")
    judge_local.add_argument("--endpoint", default="http://localhost:11434/api/chat")
    judge_local.add_argument(
        "--api-format",
        choices=("ollama", "openai"),
        default="ollama",
        help="use ollama /api/chat or an OpenAI-compatible chat completions endpoint",
    )
    judge_local.add_argument("--limit", type=int, default=0)
    judge_local.add_argument("--timeout", type=int, default=120)
    judge_local.add_argument("--knowledge", default="knowledge/seed_terms.csv")
    judge_local.add_argument("--overwrite", action="store_true")
    judge_local.set_defaults(func=judge_local_command)

    terms_local = commands.add_parser("terms-local")
    terms_local.add_argument("path")
    terms_local.add_argument("--output", default="data/term-review.csv")
    terms_local.add_argument("--model", default="gemma4:e4b")
    terms_local.add_argument("--endpoint", default="http://localhost:11434/api/chat")
    terms_local.add_argument(
        "--api-format",
        choices=("ollama", "openai"),
        default="ollama",
        help="use ollama /api/chat or an OpenAI-compatible chat completions endpoint",
    )
    terms_local.add_argument("--limit", type=int, default=0)
    terms_local.add_argument("--contexts-per-term", type=int, default=6)
    terms_local.add_argument("--min-count", type=int, default=1)
    terms_local.add_argument("--timeout", type=int, default=120)
    terms_local.add_argument("--knowledge", default="knowledge/seed_terms.csv")
    terms_local.add_argument("--overwrite", action="store_true")
    terms_local.set_defaults(func=terms_local_command)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
