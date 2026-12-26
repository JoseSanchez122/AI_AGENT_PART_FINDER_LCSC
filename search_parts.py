import json
import re
import sqlite3
from pathlib import Path

from smolagents import tool

from actualizar_catalogo import CATALOGO

# Units used to write clean values
SCALED_UNITS = {"voltage": "V", "current": "A", "resistance": "Ω", "capacitance": "F",
                "inductance": "H", "power": "W", "frequency": "Hz", "time": "s"}
FIXED_UNITS = {"temperature": "℃", "percentage": "%", "decibel": "dB"}
PREFIXES = [(1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "u"), (1e-9, "n"), (1e-12, "p")]

# Entries that are not features of the part
SKIP = {"Basic/Extended", "Status", "Manufacturer"}


def has_word(text, words):
    # True if at least one word appears as a whole word ("5V" does not match "3.5V")
    return any(re.search(rf"(?<![\w.]){re.escape(w)}s?(?!\w)", text, re.IGNORECASE) for w in words)

def has_type(text, words):
    # Like has_word, but "STM32" also matches "STM32F407"
    return any(re.search(rf"(?<![\w.]){re.escape(w)}", text, re.IGNORECASE) for w in words)

def find_rows(db, part_types, category):
    # Every part whose text contains at least one of the types (no limit here)
    text = "(mfr_part || ' ' || category || ' ' || subcategory || ' ' || COALESCE(description, ''))"
    where = " OR ".join(f"{text} LIKE ?" for _ in part_types)
    values = [f"%{t}%" for t in part_types]
    if category:  # optional: only look inside this category or subcategory
        where = f"({where}) AND (category LIKE ? OR subcategory LIKE ?)"
        values += [f"%{category}%", f"%{category}%"]
    return db.execute(f"SELECT * FROM components WHERE {where}", values)


def open_db():
    # Opens the catalog in read-only mode
    db = sqlite3.connect(Path(CATALOGO).resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    return db


def clean_value(value, kind):
    # 0.8, "current" -> "800mA"
    if value is None:
        return "?"
    if not isinstance(value, (int, float)):
        return str(value)
    if kind in SCALED_UNITS:
        for size, prefix in PREFIXES:
            if abs(value) >= size:
                return f"{value / size:g}{prefix}{SCALED_UNITS[kind]}"
    return f"{value:g}{FIXED_UNITS.get(kind, SCALED_UNITS.get(kind, ''))}"


def clean_description(row):
    # One entry per feature: {"Output Voltage": "5V", "Output Current": "800mA", ...}
    features = {}
    for name, info in json.loads(row["attributes"] or "{}").items():
        if name in SKIP or not isinstance(info, dict):
            continue
        text = info["format"]  # for example "${voltage} @ ${current}"
        for key, (value, kind) in info["values"].items():
            text = text.replace("${" + key + "}", clean_value(value, kind))
        features[name] = text
    return features


def part_text(row, description):
    # All the text of one part, with clean features: "... Output Voltage: 5V; Output Current: 800mA"
    basic = " ".join(row[c] or "" for c in ["mfr_part", "category", "subcategory", "description"])
    return basic + "; " + "; ".join(f"{name}: {value}" for name, value in description.items())


@tool
def search_parts(part_types: list, features: dict, category: str | None = None, limit: int = 1000) -> dict:
    """
    Searches a catalog of electronic components (LCSC/JLCPCB) and filters the ones that may match
    what the user asked for. This is the FIRST filter: its job is to collect candidates, not to choose the final part.

    How it works: every component of the requested type gets 1 point, plus 1 point for each requested
    feature found in its catalog data. More points means a better match with the request.

    Do NOT discard components with fewer points: the catalog often leaves out features that the
    component really has. A missing feature means "not confirmed", not "does not have it".
    Another filter will check the candidates in detail later.

    Returns {"found": total, "warnings": [...], "parts": {name: {"points", "lcsc", "description"}}}.
    Always read "warnings" first: if a feature was not found, fix the spelling or try synonyms and search again.

    Args:
        part_types: Names of the part with synonyms, in English. Example: ["mosfet"]
        features: Each wanted feature with a list of synonyms, in English.
            Example: {"channel": ["n-channel", "n channel"]}
        category: Optional. Removes every part outside this category. Only use it when you are sure of the name.
        limit: Optional. Maximum number of parts to return, 1000 by default. Parts over the limit are lost,
            so compare it with "found". Use a small number only when the user asks for a few parts.
            Use 300 or more when a feature was not found, because the good parts may have few points.
    """
    counts = {feature: 0 for feature in features}
    scored = []
    db = open_db()
    try:
        # 1) Give points to every part of that type
        for row in find_rows(db, part_types, category):
            description = clean_description(row)
            text = part_text(row, description)
            if not has_type(text, part_types):
                continue
            points = 1
            for feature, words in features.items():
                if has_word(text, words):
                    points += 1
                    counts[feature] += 1
            # Parts without separated features keep their original text
            part = {"points": points, "lcsc": row["lcsc"], "description": description or {"text": row["description"]}}
            scored.append((points, row["stock"] or 0, row["mfr_part"] or row["lcsc"], part))
    finally:
        db.close()

    # 2) Most points first, then most stock. Cut at the end
    scored.sort(key=lambda item: item[:2], reverse=True)

    # 3) {name: {"points": ..., "lcsc": ..., "description": ...}}
    parts = {}
    for _, _, name, part in scored[:limit]:
        if name in parts:  # same name, different LCSC part
            name = f"{name} ({part['lcsc']})"
        parts[name] = part

    # 4) Tell the agent which words were not found
    warnings = [f"'{feature}' {features[feature]} was found in 0 parts: check the spelling or try synonyms"
                for feature, count in counts.items() if count == 0]
    if not scored:
        warnings.append(f"No parts found for {part_types}: check the spelling, try synonyms or remove category")
    return {"found": len(scored), "warnings": warnings, "parts": parts}