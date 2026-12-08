"""Unit tests for the Khmer-aware dictation evaluation engine."""

from app.services.khmer_evaluator import (
    evaluate_dictation,
    normalize_khmer_text,
    split_grapheme_clusters,
)


def test_exact_match() -> None:
    res = evaluate_dictation("សួស្តីបងប្អូន។", "សួស្តីបងប្អូន។")
    assert res["cer"] == 0.0
    assert res["accuracy"] == 100.0
    assert res["substitutions"] == 0
    assert res["deletions"] == 0
    assert res["insertions"] == 0
    assert res["error_details"]["incorrect_characters"] == []
    assert res["error_details"]["missing_characters"] == []
    assert res["error_details"]["additional_characters"] == []


def test_one_incorrect_character() -> None:
    # ត -> ទ (1 substitution out of 4 code points: ក, ា, ត, ់ -> Wait: 4 code points)
    ref = "កាត់"
    ans = "កាទ់"
    res = evaluate_dictation(ref, ans)
    assert res["substitutions"] == 1
    assert res["deletions"] == 0
    assert res["insertions"] == 0
    assert res["cer"] == 25.0
    assert res["accuracy"] == 75.0
    assert res["error_details"]["incorrect_characters"][0]["expected"] == "ត"
    assert res["error_details"]["incorrect_characters"][0]["actual"] == "ទ"


def test_missing_khmer_combining_mark_and_diacritic() -> None:
    # កាំ (ក + ា + ំ = 3 code points) vs កា (ក + ា = 2 code points)
    res = evaluate_dictation("កាំ", "កា")
    assert res["deletions"] == 1
    assert res["cer"] == 33.33
    assert res["accuracy"] == 66.67
    missing = res["error_details"]["missing_characters"]
    assert len(missing) == 1
    assert missing[0]["expected"] == "ំ"
    assert "Nikahit" in missing[0]["expected_label"]
    # Grapheme cluster count vs Python code point length verified
    assert len("កាំ") == 3
    assert len(split_grapheme_clusters("កាំ")) == 1


def test_additional_characters_and_multiple_errors() -> None:
    res = evaluate_dictation("សៀវភៅ", "សៀវភៅថ្មី")
    assert res["insertions"] == 4
    assert len(res["error_details"]["additional_characters"]) == 4

    multi = evaluate_dictation("ភាសាខ្មែរ", "ភាសាថៃ")
    assert multi["substitutions"] + multi["deletions"] + multi["insertions"] > 1
    assert multi["accuracy"] < 100.0


def test_empty_answer_and_empty_reference_handling() -> None:
    empty_ans = evaluate_dictation("ទឹក", "")
    assert empty_ans["deletions"] == 3
    assert empty_ans["cer"] == 100.0
    assert empty_ans["accuracy"] == 0.0

    both_empty = evaluate_dictation("", "")
    assert both_empty["cer"] == 0.0
    assert both_empty["accuracy"] == 100.0

    empty_ref = evaluate_dictation("", "ក")
    assert empty_ref["cer"] == 100.0
    assert empty_ref["accuracy"] == 0.0


def test_whitespace_zwsp_and_punctuation_handling() -> None:
    # Invisible ZWSP and extra spaces / space before ។ should not penalize
    ref = "ថ្ងៃនេះ អាកាសធាតុ\u200Bល្អណាស់ ។"
    ans = "  ថ្ងៃនេះ   អាកាសធាតុល្អណាស់។  "
    assert normalize_khmer_text(ref) == normalize_khmer_text(ans)
    res = evaluate_dictation(ref, ans)
    assert res["cer"] == 0.0
    assert res["accuracy"] == 100.0

    # Meaning-changing diacritics are NOT removed
    assert normalize_khmer_text("កាំ") != normalize_khmer_text("កា")
    assert normalize_khmer_text("ប៉ា") != normalize_khmer_text("បា")


def test_long_khmer_sentence_evaluation() -> None:
    ref = (
        "នៅក្នុងប្រទេសកម្ពុជា មុខម្ហូបតាមដងផ្លូវមានប្រជាប្រិយភាពយ៉ាងខ្លាំង "
        "ហើយយើងអាចរកទិញមុខម្ហូបទាំងនោះបានយ៉ាងងាយស្រួល។"
    )
    ans = (
        "នៅក្នុងប្រទេសកម្ពុជា មុខម្ហូបតាមដងផ្លូវមានប្រជាប្រិយភាពយ៉ាងខ្លាំង "
        "ហើយយើងអាចរកទិញមុខម្ហូបទាំងនោះបានយ៉ាងងាយ។"
    )
    res = evaluate_dictation(ref, ans)
    assert res["reference_length"] > 80
    assert res["deletions"] == 5  # ស្រួល missing
    assert 0.0 < res["cer"] < 10.0
    assert res["accuracy"] > 90.0


def test_khmer_visual_equivalent_canonicalization() -> None:
    # Split េ + ា vs precomposed ោ
    res_oo = evaluate_dictation("កោ", "ក\u17C1\u17B6")
    assert res_oo["cer"] == 0.0
    assert res_oo["accuracy"] == 100.0

    # Shifter + vowel typing order (ស៊ុ vs សុ៊)
    res_shifter = evaluate_dictation("ស\u17CA\u17BB", "ស\u17BB\u17CA")
    assert res_shifter["cer"] == 0.0
    assert res_shifter["accuracy"] == 100.0

    # ាំ vs ំា
    res_am = evaluate_dictation("កាំ", "ក\u17C6\u17B6")
    assert res_am["cer"] == 0.0
    assert res_am["accuracy"] == 100.0
