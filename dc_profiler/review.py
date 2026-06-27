import csv
import os
import re
from collections import defaultdict
from typing import Dict, Iterable, List, Tuple

from .analyzer import clean_for_display
from .lexicon import CONCEPT_ALIASES, TOPIC_TERMS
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
    "body_excerpt",
    "comment_preview",
    "url",
    "notes",
]
VALID_LABELS = {"useful", "noise", "unsure"}
COMMON_REVIEW_TOKENS = {
    "그리고",
    "근데",
    "그냥",
    "나는",
    "이거",
    "저거",
    "오늘",
    "내일",
    "어제",
    "질문",
    "후기",
    "정보",
    "커피",
    "님들",
    "정도",
    "되는",
    "있는",
    "없는",
    "하면",
    "해서",
    "아시면",
    "추천",
    "바로",
    "약간",
    "원래",
    "이동",
    "dc",
}
COMMON_KOREAN_ENDINGS = (
    "합니다",
    "드립니다",
    "부탁드립니다",
    "싶다",
    "같음",
    "했는데",
    "하는데",
    "되나요",
    "인가요",
    "이에요",
    "예요",
    "네요",
    "습니다",
    "씁니다",
    "려면",
    "하려면",
    "할려면",
    "하라고해서",
    "하는거야",
    "먹는거야",
)
SLANG_HINTS = ("콜", "믕", "프", "롱", "수프", "상온", "옥소", "오드", "브뤼", "에프")
TOKEN_PATTERN = re.compile(r"[0-9A-Za-z가-힣ㄱ-ㅎㅏ-ㅣ!?.]{2,24}")

AMBIGUOUS_REVIEW_FIELDS = [
    "label",
    "post_id",
    "score",
    "ambiguity_reasons",
    "candidate_terms",
    "term_notes",
    "category",
    "created_at",
    "author",
    "is_fixed",
    "topics",
    "concepts",
    "title",
    "body_excerpt",
    "comment_preview",
    "url",
    "notes",
]


def content_excerpt(text: str, limit: int = 1600) -> str:
    cleaned = clean_for_display(text)
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rstrip() + "…"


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
                "body_excerpt": content_excerpt(post.body),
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


def write_ambiguous_review_csv(
    posts: Iterable[Post],
    analyses: Dict[int, Analysis],
    path: str,
    limit: int = 120,
    low: float = 15.0,
    high: float = 45.0,
    threshold: float = 30.0,
) -> int:
    existing = read_existing_review_annotations(path)
    rows = []
    for post in posts:
        analysis = analyses[post.post_id]
        reasons = ambiguity_reasons(post, analysis, low=low, high=high, threshold=threshold)
        if not reasons:
            continue
        label, notes, term_notes = existing.get(str(post.post_id), ("", "", ""))
        rows.append(
            {
                "label": label,
                "post_id": post.post_id,
                "score": analysis.information_score,
                "ambiguity_reasons": "|".join(reasons),
                "candidate_terms": "|".join(candidate_terms(post, analysis)),
                "term_notes": term_notes,
                "category": post.category,
                "created_at": post.created_at,
                "author": post.author.nickname,
                "is_fixed": post.author.is_fixed,
                "topics": "|".join(analysis.topics),
                "concepts": "|".join(analysis.concepts),
                "title": clean_for_display(post.title),
                "body_excerpt": content_excerpt(post.body),
                "comment_preview": clean_for_display(
                    " / ".join(comment.body for comment in post.comments[:3])
                ),
                "url": post.url,
                "notes": notes,
            }
        )

    rows.sort(
        key=lambda row: (
            -ambiguity_rank(row["ambiguity_reasons"]),
            abs(float(row["score"]) - threshold),
            row["created_at"],
        )
    )
    if limit:
        rows = rows[:limit]
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=AMBIGUOUS_REVIEW_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def read_existing_review_annotations(path: str) -> Dict[str, Tuple[str, str, str]]:
    if not os.path.exists(path):
        return {}
    result = {}
    with open(path, encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            result[row["post_id"]] = (
                row.get("label", ""),
                row.get("notes", ""),
                row.get("term_notes", ""),
            )
    return result


def ambiguity_reasons(
    post: Post,
    analysis: Analysis,
    low: float,
    high: float,
    threshold: float,
) -> List[str]:
    reasons = []
    body_length = len(post.body.strip())
    has_comments = bool(post.comments)
    comment_text_length = sum(len(comment.body.strip()) for comment in post.comments)

    if low <= analysis.information_score <= high:
        reasons.append("boundary_score")
    if analysis.information_score < threshold and post.comment_count >= 5:
        reasons.append("low_score_many_comments")
    if analysis.information_score < threshold and has_comments and comment_text_length >= 80:
        reasons.append("low_score_comment_context")
    if "잡담" in post.category and analysis.topics:
        reasons.append("chat_category_with_topics")
    if "질문" in post.category and post.comment_count >= 3:
        reasons.append("question_with_discussion")
    if body_length < 80 and post.comment_count >= 3:
        reasons.append("short_body_discussion")
    if not analysis.concepts and candidate_terms(post, analysis):
        reasons.append("unknown_terms")
    return reasons


def ambiguity_rank(reason_text: str) -> int:
    weights = {
        "boundary_score": 4,
        "unknown_terms": 4,
        "low_score_comment_context": 3,
        "question_with_discussion": 3,
        "low_score_many_comments": 2,
        "chat_category_with_topics": 2,
        "short_body_discussion": 1,
    }
    return sum(weights.get(reason, 0) for reason in reason_text.split("|"))


def candidate_terms(post: Post, analysis: Analysis, limit: int = 12) -> List[str]:
    known_terms = known_lexicon_terms()
    text = " ".join(
        [post.title, post.body]
        + [comment.body for comment in post.comments[:5]]
    )
    found = []
    seen = set()
    for match in TOKEN_PATTERN.finditer(text):
        token = match.group(0).strip(".,;:()[]{}<>\"'")
        lowered = token.lower()
        if lowered in seen:
            continue
        if len(token) < 2 or token in COMMON_REVIEW_TOKENS:
            continue
        if lowered in known_terms:
            continue
        if token.isdigit():
            continue
        if any(concept.lower() == lowered for concept in analysis.concepts):
            continue
        if looks_like_noise_token(token):
            continue
        if not looks_like_candidate_term(token):
            continue
        seen.add(lowered)
        found.append(token)
        if len(found) >= limit:
            break
    return found


def known_lexicon_terms() -> set:
    terms = set()
    for aliases in CONCEPT_ALIASES.values():
        terms.update(term.lower() for term in aliases)
    for aliases in TOPIC_TERMS.values():
        terms.update(term.lower() for term in aliases)
    return terms


def looks_like_noise_token(token: str) -> bool:
    lowered = token.lower()
    if lowered.startswith("http"):
        return True
    if lowered in {"com", "jpg", "png", "gif", "official", "app"}:
        return True
    if re.fullmatch(r"\d+(?:\.\d+)?(?:g|ml|kg|bar|rpm)", lowered):
        return True
    if len(set(token)) == 1:
        return True
    if token.endswith(COMMON_KOREAN_ENDINGS):
        return True
    return False


def looks_like_candidate_term(token: str) -> bool:
    has_ascii_or_digit = any(ch.isascii() and ch.isalnum() for ch in token)
    has_korean_jamo = any("ㄱ" <= ch <= "ㅎ" or "ㅏ" <= ch <= "ㅣ" for ch in token)
    has_symbol = any(ch in "!?." for ch in token)
    if has_ascii_or_digit or has_korean_jamo or has_symbol:
        return True
    if any(hint in token for hint in SLANG_HINTS):
        return True
    return len(token) >= 5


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


def evaluate_review(
    path: str, threshold: float, prediction: str = "score"
) -> Dict[str, float]:
    counts = {"tp": 0, "fp": 0, "tn": 0, "fn": 0, "unsure": 0, "unlabeled": 0}
    with open(path, encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            label = row.get("label", "").strip().lower()
            if prediction == "score":
                predicted = float(row["score"]) >= threshold
            elif prediction == "llm":
                predicted = row.get("llm_label", "").strip().lower() == "useful"
            else:
                raise ValueError("unknown prediction %r" % prediction)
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
