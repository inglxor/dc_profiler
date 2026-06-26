import csv
import os
from dataclasses import dataclass
from typing import Iterable, List, Sequence


DEFAULT_KNOWLEDGE_PATH = "knowledge/seed_terms.csv"


@dataclass
class KnowledgeEntry:
    term: str
    kind: str
    meaning: str
    concept: str = ""
    aliases: str = ""
    notes: str = ""

    @property
    def match_terms(self) -> List[str]:
        values = [self.term]
        values.extend(part.strip() for part in self.aliases.split("|") if part.strip())
        return [value for value in values if value]


def load_knowledge(path: str = DEFAULT_KNOWLEDGE_PATH) -> List[KnowledgeEntry]:
    if not path or not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig", newline="") as source:
        return [
            KnowledgeEntry(
                term=row.get("term", "").strip(),
                kind=row.get("kind", "").strip(),
                meaning=row.get("meaning", "").strip(),
                concept=row.get("concept", "").strip(),
                aliases=row.get("aliases", "").strip(),
                notes=row.get("notes", "").strip(),
            )
            for row in csv.DictReader(source)
            if row.get("term", "").strip()
        ]


def relevant_knowledge(
    entries: Sequence[KnowledgeEntry],
    texts: Iterable[str],
    explicit_terms: Iterable[str] = (),
    limit: int = 12,
) -> List[KnowledgeEntry]:
    haystack = "\n".join(text or "" for text in texts).lower()
    explicit = {term.lower() for term in explicit_terms if term}
    matched = []
    seen = set()
    for entry in entries:
        terms = entry.match_terms
        term_keys = {term.lower() for term in terms}
        if explicit.intersection(term_keys) or any(term.lower() in haystack for term in terms):
            if entry.term not in seen:
                matched.append(entry)
                seen.add(entry.term)
        if len(matched) >= limit:
            break
    return matched


def format_knowledge(entries: Sequence[KnowledgeEntry]) -> str:
    if not entries:
        return "없음"
    lines = []
    for entry in entries:
        alias_text = " / aliases: %s" % entry.aliases if entry.aliases else ""
        note_text = " / notes: %s" % entry.notes if entry.notes else ""
        concept_text = " / concept: %s" % entry.concept if entry.concept else ""
        lines.append(
            "- {term} ({kind}{concept}): {meaning}{aliases}{notes}".format(
                term=entry.term,
                kind=entry.kind or "unknown",
                concept=concept_text,
                meaning=entry.meaning,
                aliases=alias_text,
                notes=note_text,
            )
        )
    return "\n".join(lines)
