import csv
import json
import os
import re
from typing import Dict, Iterable, List, Optional

import requests

from .knowledge import DEFAULT_KNOWLEDGE_PATH, format_knowledge, load_knowledge, relevant_knowledge


LLM_FIELDS = [
    "llm_label",
    "llm_confidence",
    "llm_should_notify",
    "llm_reason",
    "llm_unknown_terms",
    "llm_error",
]
TERM_FIELDS = [
    "term",
    "occurrences",
    "context_post_ids",
    "contexts",
    "llm_meaning_guess",
    "llm_concept_guess",
    "llm_confidence",
    "llm_evidence",
    "llm_needs_user_confirmation",
    "user_meaning",
    "user_concept",
    "status",
    "notes",
    "llm_error",
]
VALID_LLM_LABELS = {"useful", "noise", "unsure"}
JSON_OBJECT_PATTERN = re.compile(r"\{.*\}", re.DOTALL)
TERM_STOPWORDS = {
    "콜롬비아",
    "에티오피아",
    "브라질",
    "페루",
    "케냐",
    "과테말라",
    "코스타리카",
    "파나마",
    "엘살바도르",
    "온두라스",
    "니카라과",
    "인도네시아",
    "예멘",
    "워시드",
    "내추럴",
    "허니",
    "무산소",
    "게이샤",
    "버번",
    "카투라",
    "카투아이",
    "coffee",
    "lab",
    "washed",
    "natural",
    "brazil",
    "kenya",
    "rwanda",
    "eth",
    "youtu.be",
    "m.dcinside.com",
    "board",
}


class LocalJudgeClient:
    def __init__(
        self,
        model: str,
        endpoint: str = "http://localhost:11434/api/chat",
        api_format: str = "ollama",
        timeout: int = 120,
        knowledge_path: str = DEFAULT_KNOWLEDGE_PATH,
    ):
        self.model = model
        self.endpoint = endpoint
        self.api_format = api_format
        self.timeout = timeout
        self.knowledge_entries = load_knowledge(knowledge_path)

    def judge(self, row: Dict[str, str]) -> Dict[str, str]:
        knowledge = relevant_knowledge(
            self.knowledge_entries,
            texts=[
                row.get("title", ""),
                row.get("body_excerpt", ""),
                row.get("comment_preview", ""),
                row.get("candidate_terms", ""),
                row.get("llm_unknown_terms", ""),
            ],
            explicit_terms=terms_from_row(row),
        )
        prompt = build_judge_prompt(row, knowledge_context=format_knowledge(knowledge))
        content = self.chat(system_prompt(), prompt)
        return normalize_judgement(parse_json_object(content))

    def infer_term(self, term: str, contexts: List[Dict[str, str]]) -> Dict[str, str]:
        knowledge = relevant_knowledge(
            self.knowledge_entries,
            texts=[
                term,
                " ".join(compact_context(context) for context in contexts),
            ],
            explicit_terms=[term],
        )
        prompt = build_term_prompt(
            term,
            contexts,
            knowledge_context=format_knowledge(knowledge),
        )
        content = self.chat(term_system_prompt(), prompt)
        return normalize_term_judgement(parse_json_object(content))

    def chat(self, system: str, prompt: str) -> str:
        if self.api_format == "ollama":
            return self._ollama_chat(system, prompt)
        elif self.api_format == "openai":
            return self._openai_chat(system, prompt)
        else:
            raise ValueError("unknown api_format %r" % self.api_format)

    def _ollama_chat(self, system: str, prompt: str) -> str:
        response = requests.post(
            self.endpoint,
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                "stream": False,
                "options": {
                    "temperature": 0.1,
                    "num_ctx": 4096,
                },
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()
        return data.get("message", {}).get("content", "")

    def _openai_chat(self, system: str, prompt: str) -> str:
        response = requests.post(
            self.endpoint,
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"]


def judge_review_csv(
    input_path: str,
    output_path: str,
    client: LocalJudgeClient,
    limit: int = 0,
    overwrite: bool = False,
) -> int:
    rows = read_csv_rows(input_path)
    existing = read_existing_judgements(output_path)
    judged_count = 0
    output_rows = []

    for row in rows:
        row = dict(row)
        prior = existing.get(row.get("post_id", ""))
        if prior:
            for field in LLM_FIELDS:
                row[field] = prior.get(field, row.get(field, ""))

        already_judged = row.get("llm_label") and not row.get("llm_error")
        should_judge = overwrite or not already_judged
        if should_judge and (not limit or judged_count < limit):
            try:
                judgement = client.judge(row)
                row.update(judgement)
                row["llm_error"] = ""
            except Exception as error:  # pragma: no cover - exercised in real runs.
                row["llm_error"] = str(error)
            judged_count += 1
        output_rows.append(row)

    write_csv_rows(output_rows, output_path)
    return judged_count


def infer_terms_csv(
    input_path: str,
    output_path: str,
    client: LocalJudgeClient,
    limit: int = 0,
    contexts_per_term: int = 6,
    min_count: int = 1,
    overwrite: bool = False,
) -> int:
    rows = read_csv_rows(input_path)
    term_contexts = collect_term_contexts(rows, contexts_per_term=contexts_per_term)
    existing = read_existing_terms(output_path)
    output_rows = []
    inferred_count = 0

    for term, contexts in sorted(
        term_contexts.items(),
        key=lambda item: (-len(item[1]), item[0].lower()),
    ):
        if len(contexts) < min_count:
            continue
        existing_row = existing.get(term, {})
        row = build_term_row(term, contexts, existing_row)
        already_inferred = row.get("llm_meaning_guess") and not row.get("llm_error")
        should_infer = overwrite or not already_inferred
        if should_infer and (not limit or inferred_count < limit):
            try:
                row.update(client.infer_term(term, contexts))
                row["llm_error"] = ""
            except Exception as error:  # pragma: no cover - exercised in real runs.
                row["llm_error"] = str(error)
            inferred_count += 1
        output_rows.append(row)

    write_term_rows(output_rows, output_path)
    return inferred_count


def read_csv_rows(path: str) -> List[Dict[str, str]]:
    with open(path, encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def read_existing_judgements(path: str) -> Dict[str, Dict[str, str]]:
    if not os.path.exists(path):
        return {}
    result = {}
    for row in read_csv_rows(path):
        post_id = row.get("post_id")
        if post_id:
            result[post_id] = row
    return result


def read_existing_terms(path: str) -> Dict[str, Dict[str, str]]:
    if not os.path.exists(path):
        return {}
    result = {}
    for row in read_csv_rows(path):
        term = row.get("term")
        if term:
            result[term] = row
    return result


def write_csv_rows(rows: Iterable[Dict[str, str]], path: str) -> None:
    rows = list(rows)
    if not rows:
        return
    fieldnames = list(rows[0].keys())
    for field in LLM_FIELDS:
        if field not in fieldnames:
            fieldnames.append(field)
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_term_rows(rows: Iterable[Dict[str, str]], path: str) -> None:
    rows = list(rows)
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=TERM_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def collect_term_contexts(
    rows: Iterable[Dict[str, str]],
    contexts_per_term: int = 6,
) -> Dict[str, List[Dict[str, str]]]:
    result: Dict[str, List[Dict[str, str]]] = {}
    for row in rows:
        for term in terms_from_row(row):
            contexts = result.setdefault(term, [])
            if len(contexts) >= contexts_per_term:
                continue
            contexts.append(
                {
                    "post_id": row.get("post_id", ""),
                    "category": row.get("category", ""),
                    "score": row.get("score", ""),
                    "title": row.get("title", ""),
                    "comment_preview": row.get("comment_preview", ""),
                    "topics": row.get("topics", ""),
                    "concepts": row.get("concepts", ""),
                    "candidate_terms": row.get("candidate_terms", ""),
                    "llm_unknown_terms": row.get("llm_unknown_terms", ""),
                    "llm_label": row.get("llm_label", ""),
                    "llm_reason": row.get("llm_reason", ""),
                }
            )
    return result


def terms_from_row(row: Dict[str, str]) -> List[str]:
    terms = []
    for field in ("candidate_terms", "llm_unknown_terms"):
        for term in split_terms(row.get(field, "")):
            normalized = term.strip()
            if not normalized:
                continue
            if not should_infer_term(normalized):
                continue
            if normalized not in terms:
                terms.append(normalized)
    return terms


def should_infer_term(term: str) -> bool:
    lowered = term.lower()
    if lowered in {"dc", "com", "jpg", "png"}:
        return False
    if term in TERM_STOPWORDS or lowered in TERM_STOPWORDS:
        return False
    if re.fullmatch(r"\d+(?:\.\d+)?", term):
        return False
    if re.fullmatch(r"\d+(?:\.\d+)?(?:g|ml|kg|도|분|초|bar|rpm)", lowered):
        return False
    if len(term) <= 1:
        return False
    return True


def split_terms(value: str) -> List[str]:
    return [term.strip() for term in re.split(r"[|,;/]", value or "") if term.strip()]


def build_term_row(
    term: str,
    contexts: List[Dict[str, str]],
    existing_row: Dict[str, str],
) -> Dict[str, str]:
    row = {field: existing_row.get(field, "") for field in TERM_FIELDS}
    row.update(
        {
            "term": term,
            "occurrences": str(len(contexts)),
            "context_post_ids": "|".join(context.get("post_id", "") for context in contexts),
            "contexts": " || ".join(
                compact_context(context) for context in contexts
            )[:3000],
        }
    )
    return row


def compact_context(context: Dict[str, str]) -> str:
    return (
        "[{post_id}/{category}] {title} / 본문: {body_excerpt} / 댓글: {comment_preview} "
        "/ 후보: {candidate_terms} / 모델미확인: {llm_unknown_terms}"
    ).format(
        post_id=context.get("post_id", ""),
        category=context.get("category", ""),
        title=context.get("title", ""),
        body_excerpt=context.get("body_excerpt", ""),
        comment_preview=context.get("comment_preview", ""),
        candidate_terms=context.get("candidate_terms", ""),
        llm_unknown_terms=context.get("llm_unknown_terms", ""),
    )


def system_prompt() -> str:
    return (
        "너는 한국어 커피 커뮤니티 글을 분류하는 보조 평가자다. "
        "검색/알림에 유용한 커피 정보인지 판단한다. "
        "반드시 JSON 객체 하나만 출력한다."
    )


def term_system_prompt() -> str:
    return (
        "너는 한국어 커피 커뮤니티의 은어, 약어, 장비명, 레시피명을 정리하는 용어 사전 보조자다. "
        "여러 문맥을 근거로 뜻을 추론하되, 확실하지 않으면 낮은 confidence와 확인 필요 표시를 한다. "
        "반드시 JSON 객체 하나만 출력한다."
    )


def build_judge_prompt(row: Dict[str, str], knowledge_context: str = "없음") -> str:
    return """다음 디시인사이드 커피 갤러리 글 후보를 평가해라.

판단 기준:
- useful: 레시피, 추출 변수, 원두 정보, 장비 비교/문제해결, 카페/구매 정보처럼 나중에 검색하거나 알림 받을 가치가 있음.
- noise: 잡담, 농담, 감탄, 단순 일상, 정보 없이 질문만 있는 글.
- unsure: 본문만으로 애매하거나 댓글/맥락/은어 설명이 더 필요함.
- 욕설/밈은 무시하되, 그 안에 실제 커피 정보가 있으면 useful로 본다.
- 모르는 은어/줄임말은 추측하지 말고 unknown_terms에 넣는다.
- should_notify=true는 재사용 가능한 답, 레시피, 비교 결과, 후기, 구체적 정보가 이미 들어있을 때만 사용한다.
- 단순 질문, 구매 추천 요청, 답 없는 문제 제기는 useful일 수 있어도 should_notify=false로 둔다.

반드시 아래 JSON 형식만 출력:
{{
  "label": "useful|noise|unsure",
  "confidence": 0.0,
  "should_notify": false,
  "reason": "짧은 한국어 이유",
  "unknown_terms": ["용어1", "용어2"]
}}

글 정보:
- post_id: {post_id}
- score: {score}
- ambiguity_reasons: {ambiguity_reasons}
- category: {category}
- topics: {topics}
- concepts: {concepts}
- candidate_terms: {candidate_terms}
- title: {title}
- body_excerpt: {body_excerpt}
- comment_preview: {comment_preview}
- url: {url}

관련 배경지식:
{knowledge_context}
""".format(
        post_id=row.get("post_id", ""),
        score=row.get("score", ""),
        ambiguity_reasons=row.get("ambiguity_reasons", ""),
        category=row.get("category", ""),
        topics=row.get("topics", ""),
        concepts=row.get("concepts", ""),
        candidate_terms=row.get("candidate_terms", ""),
        title=row.get("title", ""),
        body_excerpt=row.get("body_excerpt", ""),
        comment_preview=row.get("comment_preview", ""),
        url=row.get("url", ""),
        knowledge_context=knowledge_context,
    )


def build_term_prompt(
    term: str,
    contexts: List[Dict[str, str]],
    knowledge_context: str = "없음",
) -> str:
    context_lines = []
    for index, context in enumerate(contexts, start=1):
        context_lines.append(
            """문맥 {index}
- post_id: {post_id}
- category: {category}
- score: {score}
- title: {title}
- body_excerpt: {body_excerpt}
- comment_preview: {comment_preview}
- topics: {topics}
- concepts: {concepts}
- candidate_terms: {candidate_terms}
- llm_unknown_terms: {llm_unknown_terms}
- prior_llm_label: {llm_label}
- prior_llm_reason: {llm_reason}
""".format(
                index=index,
                post_id=context.get("post_id", ""),
                category=context.get("category", ""),
                score=context.get("score", ""),
                title=context.get("title", ""),
                body_excerpt=context.get("body_excerpt", ""),
                comment_preview=context.get("comment_preview", ""),
                topics=context.get("topics", ""),
                concepts=context.get("concepts", ""),
                candidate_terms=context.get("candidate_terms", ""),
                llm_unknown_terms=context.get("llm_unknown_terms", ""),
                llm_label=context.get("llm_label", ""),
                llm_reason=context.get("llm_reason", ""),
            )
        )

    return """다음 후보 용어의 의미를 여러 문맥을 보고 추론해라.

후보 용어: {term}

판단 기준:
- 커피 장비명, 모델명, 레시피명, 원두/가공/추출 용어, 커뮤니티 은어인지 판단한다.
- 확실한 고유명사/약어는 meaning_guess에 풀어서 쓴다.
- 단순 조사/일반 문장 조각/의미 없는 잡음이면 concept_guess를 noise로 둔다.
- 추측이면 confidence를 낮게 주고 needs_user_confirmation=true로 둔다.
- 문맥에 없는 사실을 지어내지 말고, 근거를 evidence에 짧게 써라.

반드시 아래 JSON 형식만 출력:
{{
  "meaning_guess": "추론한 뜻 또는 모름",
  "concept_guess": "equipment|grinder|recipe|beans|process|community_slang|noise|unknown",
  "confidence": 0.0,
  "evidence": "짧은 한국어 근거",
  "needs_user_confirmation": true
}}

등장 문맥:
{contexts}

관련 배경지식:
{knowledge_context}
""".format(
        term=term,
        contexts="\n".join(context_lines),
        knowledge_context=knowledge_context,
    )


def parse_json_object(text: str) -> Dict:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = JSON_OBJECT_PATTERN.search(text)
        if not match:
            raise
        return json.loads(match.group(0))


def normalize_judgement(data: Dict) -> Dict[str, str]:
    label = str(data.get("label", "unsure")).strip().lower()
    if label not in VALID_LLM_LABELS:
        label = "unsure"
    confidence = clamp_float(data.get("confidence", 0.0))
    unknown_terms = data.get("unknown_terms") or []
    if isinstance(unknown_terms, str):
        unknown_terms = [term.strip() for term in unknown_terms.split("|") if term.strip()]
    return {
        "llm_label": label,
        "llm_confidence": "%.2f" % confidence,
        "llm_should_notify": str(bool(data.get("should_notify", False))),
        "llm_reason": str(data.get("reason", ""))[:500],
        "llm_unknown_terms": "|".join(str(term) for term in unknown_terms),
    }


def normalize_term_judgement(data: Dict) -> Dict[str, str]:
    confidence = clamp_float(data.get("confidence", 0.0))
    return {
        "llm_meaning_guess": str(data.get("meaning_guess", ""))[:300],
        "llm_concept_guess": str(data.get("concept_guess", "unknown"))[:80],
        "llm_confidence": "%.2f" % confidence,
        "llm_evidence": str(data.get("evidence", ""))[:500],
        "llm_needs_user_confirmation": str(
            bool(data.get("needs_user_confirmation", True))
        ),
    }


def clamp_float(value: Optional[object]) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, number))
