from app.item_search import (
    classify_item_match,
    item_matches_tokens_exact,
    item_matches_tokens_fuzzy,
    search_tokens,
    token_exact_matches,
    token_fuzzy_matches,
)
from app.models import Item


def test_search_tokens_splits_punctuation():
    assert search_tokens("soccer ball") == ["soccer", "ball"]
    assert search_tokens("  Ball   Soccer  ") == ["Ball", "Soccer"]


def test_search_tokens_keeps_short_whole_query():
    assert search_tokens("ab", min_query_len=2) == ["ab"]


def test_search_tokens_drops_single_char_fragments():
    assert search_tokens("a soccer") == ["soccer"]


def test_token_fuzzy_matches_typo_in_word():
    words = ["ball", "soccer"]
    haystack = "Ball - Soccer"
    assert token_fuzzy_matches("sccer", haystack, words)
    assert token_fuzzy_matches("socer", haystack, words)
    assert not token_fuzzy_matches("tennis", haystack, words)


def test_item_matches_typo_and_reorder():
    item = Item(name="Ball - Soccer", category="balls", sku=None)
    assert item_matches_tokens_exact(item, ["soccer", "ball"])
    assert item_matches_tokens_fuzzy(item, ["sccer"])
    assert not item_matches_tokens_fuzzy(item, ["sccer", "tennis"])


def test_football_query_soccer_ball_is_fuzzy_not_exact():
    item = Item(name="Soccer Ball", category="balls", sku=None)
    words = ["soccer", "ball"]
    haystack = "Soccer Ball balls"
    assert token_fuzzy_matches("football", haystack, words)
    assert not token_exact_matches("football", haystack, words)
    assert classify_item_match(item, ["football"]) == "fuzzy"


def test_football_query_football_item_is_exact():
    item = Item(name="Youth Football", category="balls", sku=None)
    assert classify_item_match(item, ["football"]) == "exact"
