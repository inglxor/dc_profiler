import csv
import os
from collections import defaultdict
from typing import Dict, Iterable, List, Tuple

from .analyzer import clean_for_display
from .models import Analysis, Post


REVIEW_FIELDS = [
    "label",
    "post_id",
    "score",
    "category",
    "created_at",
    "author",
    "is_fixed",
    "topics",
    "concepts",
    "title",
    "comment_preview",
    "url",
    "notes",
]
VALID_LABELS = {"useful", "noise", "unsure"}


def write_review_csv(
    posts: Iterable[Post],
    analyses: Dict[int, Analysis],
    path: str,
    sample_size: int = 0,
) -> int:
    existing_labels: Dict[str, Tuple[str, str]] = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig", newline="") as source:
            for row in csv.DictReader(source):
                existing_labels[row["post_id"]] = (row.get("label", ""), row.get("notes", ""))

    rows = []
    for post in posts:
        analysis = analyses[post.post_id]
        label, notes = existing_labels.get(str(post.post_id), ("", ""))
        rows.append(
            {
                "label": label,
                "post_id": post.post_id,
                "score": analysis.information_score,
                "category": post.category,
                "created_at": post.created_at,
                "author": post.author.nickname,
                "is_fixed": post.author.is_fixed,
                "topics": "|".join(analysis.topics),
                "concepts": "|".join(analysis.concepts),
                "title": clean_for_display(post.title),
                "comment_preview": clean_for_display(
                    " / ".join(comment.body for comment in post.comments[:3])
                ),
                "url": post.url,
                "notes": notes,
            }
        )

    rows.sort(key=lambda row: (-float(row["score"]), row["created_at"]), reverse=False)
    if sample_size and len(rows) > sample_size:
        rows = stratified_sample(rows, sample_size)
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=REVIEW_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def stratified_sample(rows: List[Dict], sample_size: int) -> List[Dict]:
    """Select a deterministic, roughly even sample across 10-point score bins."""
    bins = defaultdict(list)
    for row in rows:
        score_bin = min(100, int(float(row["score"]) // 10) * 10)
        bins[score_bin].append(row)

    selected = []
    ordered_bins = sorted(bins, reverse=True)
    index = 0
    while len(selected) < sample_size:
        added = False
        for score_bin in ordered_bins:
            bucket = bins[score_bin]
            if index < len(bucket):
                selected.append(bucket[index])
                added = True
                if len(selected) >= sample_size:
                    break
        if not added:
            break
        index += 1
    return selected


def evaluate_review(path: str, threshold: float) -> Dict[str, float]:
    counts = {"tp": 0, "fp": 0, "tn": 0, "fn": 0, "unsure": 0, "unlabeled": 0}
    with open(path, encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            label = row.get("label", "").strip().lower()
            predicted = float(row["score"]) >= threshold
            if not label:
                counts["unlabeled"] += 1
            elif label == "unsure":
                counts["unsure"] += 1
            elif label == "useful":
                counts["tp" if predicted else "fn"] += 1
            elif label == "noise":
                counts["fp" if predicted else "tn"] += 1
            else:
                raise ValueError("unknown label %r for post %s" % (label, row["post_id"]))

    precision_denominator = counts["tp"] + counts["fp"]
    recall_denominator = counts["tp"] + counts["fn"]
    precision = counts["tp"] / precision_denominator if precision_denominator else 0.0
    recall = counts["tp"] / recall_denominator if recall_denominator else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return dict(counts, precision=precision, recall=recall, f1=f1)
