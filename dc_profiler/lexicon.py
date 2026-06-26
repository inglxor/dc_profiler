from typing import Dict, List, Set, Tuple


# 긴 표현부터 검사하여 "에프콜"이 "에프"에 먼저 잡히는 일을 피한다.
CONCEPT_ALIASES: Dict[str, List[str]] = {
    "aeropress_percolation": [
        "에어로프레스 퍼콜레이션",
        "트리콜레이트식 에어로프레스",
        "트리콜레이트처럼",
        "에프콜",
    ],
    "aeropress": ["aeropress", "aeropresso", "에어로프레스", "에프"],
    "oxo_rapid_brewer": [
        "oxo rapid brewer",
        "옥소 래피드 브루어",
        "옥소 래피드",
        "rapid brewer",
        "옥소",
        "oxo",
    ],
    "brewstar": ["brewstar", "브뤼스타", "브류스타", "브루스타", "브뤼"],
    "tricolate": ["tricolate", "트리콜레이트", "트리콜"],
    "pourover": ["푸어오버", "핸드드립", "드립"],
    "espresso": ["에스프레소", "에쏘", "에쏘"],
}

TOPIC_TERMS: Dict[str, List[str]] = {
    "recipe": [
        "레시피", "추출", "분쇄도", "클릭", "물온도", "수온", "뜸", "푸어",
        "교반", "바이패스", "유속", "수율", "농도", "tds",
    ],
    "equipment": [
        "그라인더", "드리퍼", "필터", "버", "날", "주전자", "서버", "바스켓",
        "압력", "펌프", "보일러", "온도계",
    ],
    "beans": [
        "원두", "로스터리", "로스팅", "배전", "프로세싱", "워시드", "내추럴",
        "허니", "발효", "품종", "산지", "농장",
    ],
    "theory": [
        "실험", "비교", "측정", "변수", "가설", "결과", "재현", "근거",
        "추출률", "굴절계",
    ],
}

# 표시용 마스킹 목록이다. 정보성 판정 전 원문 의미는 별도로 보존한다.
PROFANITY = [
    "씨발", "시발", "ㅅㅂ", "병신", "ㅂㅅ", "개새끼", "좆", "지랄",
    "보지", "자지", "씹", "애미", "한남", "한녀",
]

BOILERPLATE = [
    "- dc official app",
    "dc official app",
    "디시인사이드 앱으로 작성",
]


def concept_matches(text: str) -> Tuple[str, Set[str]]:
    normalized = text
    concepts: Set[str] = set()
    aliases = []
    for concept, terms in CONCEPT_ALIASES.items():
        for term in terms:
            aliases.append((term, concept))

    for alias, concept in sorted(aliases, key=lambda item: len(item[0]), reverse=True):
        if alias.lower() in normalized.lower():
            concepts.add(concept)
            normalized += " [" + concept + "]"
    return normalized, concepts


def topic_matches(text: str) -> Set[str]:
    lowered = text.lower()
    return {
        topic
        for topic, terms in TOPIC_TERMS.items()
        if any(term.lower() in lowered for term in terms)
    }
