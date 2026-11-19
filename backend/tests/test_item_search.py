from app.item_search import item_matches_tokens, search_tokens, token_fuzzy_matches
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


def test_item_matches_tokens_typo_and_reorder():
    item = Item(name="Ball - Soccer", category="balls", sku=None)
    assert item_matches_tokens(item, ["soccer", "ball"])
    assert item_matches_tokens(item, ["sccer"])
    assert not item_matches_tokens(item, ["sccer", "tennis"])