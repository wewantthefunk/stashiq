"""Token-aware, typo-tolerant matching for inventory search."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Literal, Sequence

from rapidfuzz.distance import Levenshtein
from sqlalchemy.orm import Session

from app.models import BinContent, Item

if TYPE_CHECKING:
    import uuid

MatchKind = Literal["exact", "fuzzy"]

_TOKEN_SPLIT = re.compile(r"[\s\-_/.,;:+|&()]+")

MIN_TOKEN_LEN = 2


def search_tokens(term: str, *, min_query_len: int = 2) -> list[str]:
    """Split a query into tokens; drop very short fragments unless they are the whole query."""
    trimmed = term.strip()
    if not trimmed:
        return []
    raw = [t for t in _TOKEN_SPLIT.split(trimmed) if t]
    tokens = [t for t in raw if len(t) >= MIN_TOKEN_LEN]
    if not tokens and len(trimmed) >= min_query_len:
        return [trimmed]
    return tokens


def _field_words(*parts: str | None) -> list[str]:
    words: list[str] = []
    for part in parts:
        if not part:
            continue
        for piece in _TOKEN_SPLIT.split(part):
            if len(piece) >= MIN_TOKEN_LEN:
                words.append(piece.lower())
    return words


def _item_haystack(item: Item) -> tuple[str, list[str]]:
    haystack = " ".join(p for p in (item.name, item.category, item.sku) if p)
    words = _field_words(item.name, item.category, item.sku)
    return haystack, words


def _max_edit_distance(token: str, candidate: str) -> int:
    n = min(len(token), len(candidate))
    if n <= 3:
        return 0
    if n <= 6:
        return 1
    return 2


def token_exact_matches(token: str, haystack: str, words: Sequence[str]) -> bool:
    """Token matches without typos or loose reverse-substring rules."""
    q = token.lower()
    h = haystack.lower()
    if len(q) < 3:
        return q in h
    if q in h:
        return True
    for word in words:
        if q == word or q in word:
            return True
    return False


def token_fuzzy_matches(token: str, haystack: str, words: Sequence[str]) -> bool:
    """True if token matches exactly or within edit-distance tolerance."""
    if token_exact_matches(token, haystack, words):
        return True

    q = token.lower()
    h = haystack.lower()

    if len(q) < 3:
        return q in h

    for word in words:
        if word in q:
            return True
        limit = _max_edit_distance(q, word)
        if limit == 0:
            continue
        if abs(len(q) - len(word)) > limit:
            continue
        if Levenshtein.distance(q, word) <= limit:
            return True

    for word in words:
        if len(word) < len(q):
            continue
        limit = _max_edit_distance(q, word)
        if limit == 0:
            continue
        for start in range(len(word) - len(q) + 1):
            slice_ = word[start : start + len(q)]
            if Levenshtein.distance(q, slice_) <= limit:
                return True

    return False


def item_matches_tokens_exact(item: Item, tokens: Sequence[str]) -> bool:
    haystack, words = _item_haystack(item)
    return all(token_exact_matches(t, haystack, words) for t in tokens)


def item_matches_tokens_fuzzy(item: Item, tokens: Sequence[str]) -> bool:
    haystack, words = _item_haystack(item)
    return all(token_fuzzy_matches(t, haystack, words) for t in tokens)


def classify_item_match(
    item: Item, tokens: Sequence[str]
) -> MatchKind | None:
    if item_matches_tokens_exact(item, tokens):
        return "exact"
    if item_matches_tokens_fuzzy(item, tokens):
        return "fuzzy"
    return None


def find_matching_items(
    db: Session, tokens: Sequence[str]
) -> dict[uuid.UUID, MatchKind]:
    """Items with stock in at least one bin, labeled exact vs fuzzy."""
    items = (
        db.query(Item)
        .join(BinContent, BinContent.item_id == Item.id)
        .distinct()
        .all()
    )
    matched: dict[uuid.UUID, MatchKind] = {}
    for item in items:
        kind = classify_item_match(item, tokens)
        if kind is not None:
            matched[item.id] = kind
    return matched


def search_hit_sort_key(match_kind: MatchKind, bin_id: str) -> tuple[int, str]:
    tier = 0 if match_kind == "exact" else 1
    return (tier, bin_id)