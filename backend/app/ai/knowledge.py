"""Approved answers ("training"): find the entries that match a customer's question.

Matching is plain word overlap, so it is predictable and costs no extra AI calls:
the server picks the best entries and hands them to the AI with the question.
Admins add other words customers use in `keywords` to widen a match.
"""

import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import KnowledgeEntry, utcnow

MAX_MATCHES = 3
MIN_SCORE = 3

STOPWORDS = set(
    """a about after all also am an and any are as at be been but by can could do does did for from get got
    have has had how i if in into is it its just me my of on or our please so than that the their them then there
    these they this to us was we were what when where which who why will with would you your yours i'm im
    hi hello hey kindly want need know tell much many there's what's""".split()
)


def stem(w: str) -> str:
    """Rough English stemmer: cover/covered/covers, drive/driving, vehicle/vehicles match."""
    if len(w) <= 3 or w.isdigit():
        return w
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    for suffix in ("ing", "ed", "es", "s"):
        if w.endswith(suffix) and not w.endswith("ss") and len(w) - len(suffix) >= 3:
            w = w[: -len(suffix)]
            break
    if w.endswith("e") and len(w) > 3:
        w = w[:-1]
    return w


def token_list(text: str | None) -> list[str]:
    """Meaningful words, stemmed, in order (repeats kept)."""
    words = re.findall(r"[a-z0-9]+", (text or "").lower().replace("'", "").replace("\u2019", ""))
    return [stem(w) for w in words if w not in STOPWORDS and len(w) > 1]


def tokens(text: str | None) -> set[str]:
    return set(token_list(text))


@dataclass
class Match:
    entry: KnowledgeEntry
    score: int


def score(query: set[str], entry: KnowledgeEntry) -> int:
    q = tokens(entry.question)
    k = tokens(entry.keywords)
    a = tokens(entry.answer)
    total = 0
    for t in query:
        if t in q or t in k:
            total += 3
        elif t in a:
            total += 1
    return total


def find_answers(db: Session, question: str, *, include_inactive: bool = False,
                 limit: int = MAX_MATCHES) -> list[Match]:
    query = tokens(question)
    if not query:
        return []
    stmt = select(KnowledgeEntry)
    if not include_inactive:
        stmt = stmt.where(KnowledgeEntry.is_active)
    matches = [Match(e, score(query, e)) for e in db.scalars(stmt)]
    matches = [m for m in matches if m.score >= MIN_SCORE]
    matches.sort(key=lambda m: (-m.score, m.entry.id))
    return matches[:limit]


def mark_used(matches: list[Match]) -> None:
    now = utcnow()
    for m in matches:
        m.entry.times_used = (m.entry.times_used or 0) + 1
        m.entry.last_used_at = now
