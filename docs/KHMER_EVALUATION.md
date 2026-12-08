# Khmer-Aware Dictation Evaluation Strategy

## 1. Text Normalization Rules

Implemented in [`khmer_evaluator.py`](../backend/app/services/khmer_evaluator.py):

1. **Canonical Unicode Normalization (`NFC`)**: Unifies decomposed/reordered code point representations into canonical NFC form.
2. **Invisible Formatting Removal**: Strips zero-width break/joiner hints (`U+200B` ZWSP, `U+200C` ZWNJ, `U+200D` ZWJ, `U+FEFF`, `U+00AD`) that Khmer keyboards and word processors emit inconsistently and that are invisible to students.
3. **Visual-Equivalent Khmer Canonicalization**: Unifies visually identical keyboard entry variants without stripping any meaningful signs:
   - Split vowel `េ` + `ា` (`U+17C1 U+17B6`) → precomposed `ោ` (`U+17C4`).
   - `ំ` + `ា` (`U+17C6 U+17B6`) → canonical `ាំ` (`U+17B6 U+17C6`).
   - Register shifters (`៉`/`៊`) typed after dependent vowels (`\u17B7–\u17BD`) → canonical shifter-first order.
4. **Whitespace & Harmless Spacing**: Collapses repeated spaces/tabs/newlines/NBSP into a single space, trims leading/trailing whitespace, and removes spaces immediately preceding sentence-end punctuation (`។`, `៕`, `?`, `!`) — e.g. `"ល្អ ។"` and `"ល្អ។"` compare identically without changing meaning.
5. **Strict Diacritic & Sign Preservation**: Meaningful Khmer signs and diacritics (`ំ`, `ះ`, `ៈ`, `៉`, `៊`, `់`, `៌`, `៍`, `័`, `៑`, `ៗ`, dependent vowels, and `្` coeng subscripts) are **never** stripped.
6. **Vocabulary & Punctuation**: Valid Khmer words typed by students are evaluated directly against the exercise's reference text without dictionary-exclusion penalties. An optional `ignore_punctuation` parameter is provided for punctuation-insensitive comparison when needed, while defaulting to `False`.

---

## 2. Unicode Code Points vs. Grapheme Clusters Investigation

Khmer script combines base consonants (`ក`–`អ`), subscript coeng signs (`្` + consonant), dependent vowels, and diacritics into multi-code-point visual syllables (e.g. `ខ្ញុំ` has 5 Unicode code points but 1–2 grapheme clusters).

| Approach | Example (`កាំ` vs `កា`) | Behavior | Educational Impact |
|---|---|---|---|
| **Grapheme Clusters (`\X`)** | `['កាំ']` vs `['កា']` | Treats entire cluster as 1 substitution (`CER = 100%`, `Acc = 0%`) | Over-penalizes a single missing diacritic and hides *which* mark (`ំ`) was missed. |
| **Unicode Code Points (NFC)** | `['ក','ា','ំ']` vs `['ក','ា']` | Detects 1 deletion (`ំ`) out of 3 code points (`CER = 33.33%`, `Acc = 66.67%`) | Pinpoints the exact missing/incorrect vowel, coeng, or diacritic and matches standard Khmer ASR/OCR CER. |

**Chosen Strategy**:
- **Primary CER & Accuracy** use **NFC-normalized Unicode code points** via Wagner-Fischer Levenshtein alignment, paired with readable labels (`KHMER_MARK_NAMES`) for combining marks (e.g. `ំ (Nikahit)`, `្ (Coeng subscript)`).
- **Secondary Grapheme Summary** (`regex.findall(r"\X", ...)`) is also included in `error_details.grapheme_summary` so callers/analytics can inspect visual cluster counts and cluster-level CER alongside code-point CER.

---

## 3. Known Limitations

1. **Multi-part vowels & alternative keyboard orders**: Visually similar sequences typed with non-standard sign orders (e.g. `េ` + `ា` vs precomposed `ោ` `U+17C4`, which NFC keeps distinct unless normalized specifically, or `៉`/`៊` vs `ុ`) can count as 2 edits if not ordered identically.
2. **Optional word-internal spaces**: Khmer does not mandate spaces between every word; differing optional spacing between clauses adds space insertions/deletions in strict character alignment.
3. **Spelling variants**: Historically accepted variants (e.g., `អោយ` vs `ឲ្យ`) are treated literally against the curated reference text unless normalized externally.
4. **CER > 100%**: When a student types many more extra characters than the reference length `N`, `(S + D + I) / N × 100` can exceed `100%`; `accuracy = max(0, 100 - CER)` safely clamps accuracy at `0.0`.
