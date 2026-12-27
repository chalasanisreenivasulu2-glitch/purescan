from __future__ import annotations

import re
import unicodedata
from typing import Any


def normalize_barcode(raw_barcode: str | None) -> str | None:
    if not raw_barcode:
        return None
    digits = re.sub(r"\D", "", str(raw_barcode))
    if not (8 <= len(digits) <= 14):
        return None
    return digits[:14]


def clean_ocr_text(raw_text: str | None) -> str:
    if not raw_text:
        return ""
    text = unicodedata.normalize("NFKC", str(raw_text))
    # Fix common OCR confusions in ingredient / numeric contexts
    text = text.replace("•", ",").replace("·", ",").replace(";", ",")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()


def split_ingredients(raw_ingredients: str | list[str] | None) -> list[str]:
    if raw_ingredients is None:
        return []
    if isinstance(raw_ingredients, list):
        pieces = raw_ingredients
    else:
        cleaned = clean_ocr_text(raw_ingredients)
        cleaned = re.sub(r"^\s*ingredients?\s*[:\-]\s*", "", cleaned, flags=re.IGNORECASE)
        pieces = re.split(r"[,\n]+", cleaned)

    results: list[str] = []
    for piece in pieces:
        item = re.sub(r"\s+", " ", str(piece)).strip(" .:-")
        if len(item) >= 2:
            results.append(item)
    return results


def parse_float_metric(value: Any, min_val: float | None = None, max_val: float | None = None) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        num = float(value)
    else:
        match = re.search(r"-?\d+(?:\.\d+)?", str(value).replace(",", "."))
        if not match:
            return None
        num = float(match.group(0))

    if min_val is not None and num < min_val:
        return None
    if max_val is not None and num > max_val:
        return None
    return round(num, 2)