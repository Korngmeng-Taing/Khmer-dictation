# How Khmer Spelling Grading Works

Implemented in [`backend/app/services/khmer_evaluator.py`](../backend/app/services/khmer_evaluator.py).

## 1. Text Cleaning Before Comparing

Khmer keyboards can type the exact same word in slightly different invisible ways. Before grading, the app cleans both the reference text and the student's answer so students are not unfairly marked wrong:

1. **Standard Unicode (NFC)**: Puts Khmer characters into one standard Unicode form.
2. **Remove Invisible Characters**: Strips zero-width spaces and joiners (`U+200B`, `U+200C`, `U+200D`, `U+FEFF`, `U+00AD`) that students cannot see.
3. **Fix Identical-Looking Key Orders**:
   - `េ` + `ា` → `ោ`
   - `ំ` + `ា` → `ាំ`
   - Register shifters (`៉`/`៊`) typed after a vowel → shifter-first order
4. **Clean Extra Spaces**: Collapses double spaces and ignores extra spaces right before sentence endings (`។`, `៕`, `?`, `!`), so `"ល្អ ។"` and `"ល្អ។"` match.
5. **Keep Real Khmer Marks**: Vowels, subscript coengs (`្`), and diacritics (`ំ`, `ះ`, `់`, `៉`, `៊`, etc.) are **never** removed—if a student misses one, it is counted as a mistake.

---

## 2. Why We Grade by Unicode Characters (Not Whole Clusters)

A single visual Khmer syllable (like `កាំ`) is built from multiple Unicode characters (`ក` + `ា` + `ំ`).

| Method | Example (`កាំ` vs `កា`) | Result | Why it matters for learners |
|---|---|---|---|
| **Whole Cluster (`\X`)** | `['កាំ']` vs `['កា']` | 1 wrong out of 1 (`0%` accuracy) | Too harsh for missing one small mark, and does not show *which* mark was missed. |
| **Unicode Characters (NFC)** | `['ក','ា','ំ']` vs `['ក','ា']` | 1 missing (`ំ`) out of 3 (`66.67%` accuracy) | Fair score, shows the exact missing mark (`ំ (Nikahit)`), and matches standard Khmer CER. |

- **Main Score**: Uses NFC Unicode characters with Levenshtein alignment (`substitutions`, `deletions`, `insertions`) to calculate:
  - `CER = (S + D + I) / N × 100`
  - `Accuracy = max(0, 100 - CER)`
- **Extra Summary**: Also includes whole-cluster stats in `error_details.grapheme_summary`.

---

## 3. Known Limits

1. **Optional Spaces**: Khmer does not require spaces between every word, so extra or missing spaces count as space differences.
2. **Spelling Variants**: Traditional alternate spellings (such as `អោយ` vs `ឲ្យ`) are compared strictly against the saved reference text.
3. **Very Long Wrong Answers**: If a student types far more characters than the reference text, CER can go above `100%`, while Accuracy safely stops at `0%`.
