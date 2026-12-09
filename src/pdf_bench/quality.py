"""Agreement diagnostics, not a claim that pypdf is ground truth."""

from collections import Counter
from difflib import SequenceMatcher
import hashlib
import json
import re
import unicodedata


def normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def fingerprint(pages: list[str]) -> str:
    # JSON preserves page boundaries, including empty pages.
    return hashlib.sha256(json.dumps(pages, ensure_ascii=False).encode()).hexdigest()


def counts(pages: list[str]) -> dict:
    text = "".join(pages)
    return {
        "pages": len(pages), "characters": len(text),
        "nonempty_pages": sum(bool(p.strip()) for p in pages),
        "hebrew_characters": sum("\u0590" <= c <= "\u05ff" for c in text),
        "replacement_characters": text.count("\ufffd"),
        "page_characters": [len(p) for p in pages],
    }


def overlap(reference: Counter, candidate: Counter) -> dict:
    common = sum((reference & candidate).values())
    r, c = reference.total(), candidate.total()
    recall = common / r if r else 1.0
    precision = common / c if c else (1.0 if not r else 0.0)
    f1 = 2 * common / (r + c) if r + c else 1.0
    return {"recall": recall, "precision": precision, "f1": f1}


def compare(reference: list[str], candidate: list[str]) -> dict:
    diagnostics = []
    for index in range(max(len(reference), len(candidate))):
        present = index < len(reference) and index < len(candidate)
        r = reference[index] if index < len(reference) else ""
        c = candidate[index] if index < len(candidate) else ""
        rt, ct = re.findall(r"\w+", normalized(r)), re.findall(r"\w+", normalized(c))
        diagnostics.append({
            "page": index + 1,
            "present_in_both": present,
            "exact_match": present and r == c,
            "normalized_match": present and normalized(r) == normalized(c),
            "alphanumeric_overlap": overlap(Counter(x for x in r if x.isalnum()),
                                               Counter(x for x in c if x.isalnum())),
            "token_overlap": overlap(Counter(rt), Counter(ct)),
            "ordered_token_similarity": SequenceMatcher(None, rt, ct, autojunk=False).ratio(),
        })
    return {"page_count_matches": len(reference) == len(candidate),
            "normalized_matching_pages": sum(p["normalized_match"] for p in diagnostics),
            "per_page": diagnostics}
