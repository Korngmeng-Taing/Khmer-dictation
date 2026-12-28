import re, unicodedata
VOCAB_CHARS={'ល', 'ទ', 'ៃ', 'ូ', 'ី', '-', 'ឪ', 'ឈ', 'ឮ', ' ', 'ើ', 'ោ', 'ះ', 'ដ', 'ញ', 'ឭ', 'ខ', 'ឫ', 'េ', 'ឌ', 'ង', 'ផ', 'ៈ', 'ែ', 'ច', 'ា', 'ថ', 'ធ', 'ុ', 'ឺ', '័', 'ឡ', 'ឆ', 'ស', 'ឧ', 'ឱ', 'ជ', 'ៅ', 'ិ', 'ព', 'ក', 'រ', 'ហ', 'ន', 'ឋ', 'អ', '់', '1', 'ឹ', '៌', 'ឬ', 'ឃ', 'ំ', '៉', '_', 'ភ', '៍', 'ួ', 'ៀ', '៏', '្', 'ឯ', 'ម', 'q', 'ណ', '៊', 'ត', 'ឥ', 'គ', 'ប', 'ឿ', 'យ', 'វ', '៎'}
def clean_khmer_text(text):
    # Keep a phrase break at punctuation. Ignore spaces from word segmentation.
    s=unicodedata.normalize("NFC", str(text))
    if any(ch.isdigit() for ch in s):
        raise ValueError("Please spell out numbers in Khmer")
    phrases=re.split(r"[។៕!?.,៖，…]+",s)
    def compact(p):
        return "".join(ch for ch in p if ch in VOCAB_CHARS and not ch.isspace())
    return " ".join(filter(None,map(compact,phrases)))
