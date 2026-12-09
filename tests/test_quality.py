import pytest

from pdf_bench.quality import compare, counts, fingerprint, normalized


def test_normalization_handles_whitespace_and_canonical_unicode():
    assert normalized("  Cafe\u0301\r\n  hello\tworld ") == "Café hello world"
    result = compare(["Cafe\u0301\nhello"], ["Café  hello"])
    assert result["per_page"][0]["exact_match"] is False
    assert result["normalized_matching_pages"] == 1


def test_fingerprint_preserves_page_boundaries_and_blank_pages():
    assert fingerprint(["ab", "c"]) != fingerprint(["a", "bc"])
    assert fingerprint(["text", ""]) != fingerprint(["text"])
    assert fingerprint(["שלום", ""]) == fingerprint(["שלום", ""])


def test_counts_preserve_blank_pages_and_detect_replacements():
    result = counts(["אב\ufffd", " \n", ""])
    assert result == {
        "pages": 3,
        "characters": 5,
        "nonempty_pages": 1,
        "hebrew_characters": 2,
        "replacement_characters": 1,
        "page_characters": [3, 2, 0],
    }


def test_token_order_difference_is_visible_despite_perfect_bag_overlap():
    result = compare(["אחד שתיים שלוש"], ["שלוש שתיים אחד"])
    page = result["per_page"][0]
    assert page["normalized_match"] is False
    assert page["alphanumeric_overlap"]["f1"] == 1
    assert page["token_overlap"]["f1"] == 1
    assert page["ordered_token_similarity"] < 1


def test_missing_blank_page_does_not_count_as_matching():
    result = compare(["same", ""], ["same"])
    assert result["page_count_matches"] is False
    assert result["normalized_matching_pages"] == 1
    assert len(result["per_page"]) == 2
    missing = result["per_page"][1]
    assert missing["present_in_both"] is False
    assert missing["exact_match"] is False
    assert missing["normalized_match"] is False


def test_extra_candidate_page_is_reported():
    result = compare(["same"], ["same", "extra"])
    assert result["page_count_matches"] is False
    assert result["per_page"][1]["present_in_both"] is False
    assert result["per_page"][1]["token_overlap"]["precision"] == 0


@pytest.mark.parametrize(
    ("reference", "candidate", "expected"),
    [([""], [""], 1), (["words"], [""], 0), ([""], ["words"], 0)],
)
def test_empty_text_overlap_is_defined(reference, candidate, expected):
    page = compare(reference, candidate)["per_page"][0]
    assert page["token_overlap"]["f1"] == expected
    assert page["alphanumeric_overlap"]["f1"] == expected


def test_empty_documents_compare_without_division_by_zero():
    assert compare([], []) == {
        "page_count_matches": True,
        "normalized_matching_pages": 0,
        "per_page": [],
    }
