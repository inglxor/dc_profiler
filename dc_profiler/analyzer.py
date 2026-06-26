import re
from typing import List, Tuple

from .lexicon import BOILERPLATE, PROFANITY, concept_matches, topic_matches
from .models import Analysis, Post


MEASUREMENT_PATTERN = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:g|그램|ml|㎖|도|℃|초|분|bar|클릭|rpm)\b",
    re.IGNORECASE,
)
RATIO_PATTERN = re.compile(r"\b1\s*:\s*\d+(?:\.\d+)?\b")
URL_PATTERN = re.compile(r"https?://\S+")
SPACE_PATTERN = re.compile(r"[ \t]+")
BLANK_PATTERN = re.compile(r"\n{3,}")


def clean_for_display(text: str) -> str:
    cleaned = text
    for phrase in BOILERPLATE:
        cleaned = re.sub(re.escape(phrase), " ", cleaned, flags=re.IGNORECASE)
    cleaned = URL_PATTERN.sub("[링크]", cleaned)
    for word in sorted(PROFANITY, key=len, reverse=True):
        cleaned = re.sub(re.escape(word), "＊" * len(word), cleaned, flags=re.IGNORECASE)
    cleaned = SPACE_PATTERN.sub(" ", cleaned)
    cleaned = BLANK_PATTERN.sub("\n\n", cleaned)
    return cleaned.strip()


def score_information(post: Post) -> Tuple[float, List[str]]:
    comment_text = "\n".join(comment.body for comment in post.comments)
    text = post.title + "\n" + post.body + "\n" + comment_text
    score = 0.0
    reasons: List[str] = []
    topics = topic_matches(text)
    measurements = MEASUREMENT_PATTERN.findall(text)

    category_weights = {
        "정보": 22,
        "레시피": 24,
        "원두후기": 15,
        "장비": 14,
        "질문": 3,
    }
    for category, weight in category_weights.items():
        if category in post.category:
            score += weight
            reasons.append("정보성 말머리: " + category)
            break

    if measurements:
        score += min(24, 6 + len(measurements) * 3)
        reasons.append("구체적 수치 %d개" % len(measurements))

    if RATIO_PATTERN.search(text):
        score += 8
        reasons.append("추출 비율 포함")

    if topics:
        score += min(24, len(topics) * 8)
        reasons.append("분야 단서: " + ", ".join(sorted(topics)))

    if any(term in text for term in ("비교", "장단점", "차이", "테스트", "실험", "결과")):
        score += 12
        reasons.append("비교·실험 표현")

    if len(post.body.strip()) >= 250:
        score += 8
        reasons.append("충분한 본문 길이")
    elif len(post.body.strip()) < 35:
        score -= 12
        reasons.append("본문이 매우 짧음")

    if post.is_recommended:
        score += 8
        reasons.append("개념글")
    score += min(8, post.recommendations * 0.5)

    if post.comment_count >= 5:
        score += min(6, post.comment_count * 0.3)
        reasons.append("댓글 토론 존재")

    informative_comments = [
        comment
        for comment in post.comments
        if topic_matches(comment.body)
        or MEASUREMENT_PATTERN.search(comment.body)
        or RATIO_PATTERN.search(comment.body)
    ]
    if informative_comments:
        score += min(14, 4 + len(informative_comments) * 2)
        reasons.append("댓글 정보 신호 %d개" % len(informative_comments))

    return max(0.0, min(100.0, round(score, 1))), reasons


def analyze_post(post: Post, threshold: float = 30.0) -> Analysis:
    comment_text = "\n".join(comment.body for comment in post.comments)
    raw_text = post.title + "\n" + post.body + "\n" + comment_text
    cleaned = clean_for_display(raw_text)
    normalized, concepts = concept_matches(cleaned)
    topics = sorted(topic_matches(normalized))
    score, reasons = score_information(post)
    return Analysis(
        post_id=post.post_id,
        cleaned_text=cleaned,
        normalized_text=normalized,
        concepts=sorted(concepts),
        topics=topics,
        information_score=score,
        reasons=reasons,
        is_information=score >= threshold,
    )
