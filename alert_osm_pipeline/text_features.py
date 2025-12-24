from __future__ import annotations
import re
from typing import List

# Route patterns: M15, M15-SBS, BxM1, QM2, etc (basic)
ROUTE_RE = re.compile(r"\b(?:BxM|BM|QM|Bx|M|Q|B|X)\s*\d{1,3}(?:-SBS)?\b", flags=re.IGNORECASE)

TOKEN_RE = re.compile(r"[A-Za-z0-9']+|&")

# A very lightweight street extractor (not perfect, but mirrors notebook intent).
# You can extend this list/patterns if needed.
STREET_RE = re.compile(
    r"\b(?:[EW]\s*\d{1,3}(?:st|nd|rd|th)\s*St|"
    r"\d{1,3}(?:st|nd|rd|th)\s*Ave|"
    r"(?:Lexington|Madison|Park|Broadway|Columbus|Amsterdam|Riverside)\s*Ave|"
    r"(?:Fifth|Sixth|Seventh|Eighth|Ninth|Tenth)\s*Avenue|"
    r"(?:5th|6th|7th|8th|9th|10th)\s*Ave|"
    r"(?:1st|2nd|3rd|4th)\s*Ave|"
    r"(?:St\.?\s*|Saint\s*)[A-Za-z]+\b"
    r")",
    flags=re.IGNORECASE
)

def normalize_route(t: str) -> str:
    t = t.replace(" ", "")
    low = t.lower()
    if low.startswith("bxm"):
        return "BxM" + t[3:]
    if low.startswith("bm"):
        return "BM" + t[2:]
    if low.startswith("qm"):
        return "QM" + t[2:]
    if low.startswith("bx"):
        return "Bx" + t[2:]
    if low.startswith("m"):
        return "M" + t[1:]
    if low.startswith("q"):
        return "Q" + t[1:]
    if low.startswith("b"):
        return "B" + t[1:]
    if low.startswith("x"):
        return "X" + t[1:]
    return t

def extract_routes_regex(text: str) -> List[str]:
    if not isinstance(text, str):
        return []
    raw = ROUTE_RE.findall(text)
    out = []
    seen = set()
    for r in raw:
        nr = normalize_route(r)
        if nr not in seen:
            seen.add(nr)
            out.append(nr)
    return out

def classify_notes(text: str) -> str:
    if not isinstance(text, str):
        return "other"
    s = text.lower()
    if any(w in s for w in ["detour", "reroute", "re-route"]):
        return "detour"
    if any(w in s for w in ["delay", "delays", "longer wait", "extra travel time"]):
        return "delay"
    if any(w in s for w in ["suspend", "suspension", "part-suspended", "partial suspension"]):
        return "suspension"
    if any(w in s for w in ["bypass", "bypassing", "skipping", "skip stop", "stops are being bypassed"]):
        return "stop_bypassed"
    if any(w in s for w in ["stop moved", "temporary stop relocation", "temporary stop move"]):
        return "stop_moved"
    if any(w in s for w in ["planned work", "construction", "maintenance"]):
        return "planned_work"
    if any(w in s for w in ["service change", "modified service", "route change"]):
        return "service_change"
    return "other"

def regex_tokenize(text: str) -> list[str]:
    if not isinstance(text, str):
        return []
    return TOKEN_RE.findall(text)

def extract_streets_regex(text: str) -> list[str]:
    if not isinstance(text, str):
        return []
    matches = [m.strip() for m in STREET_RE.findall(text)]
    # de-dup preserving order
    out, seen = [], set()
    for m in matches:
        k = re.sub(r"\s+", " ", m)
        if k.lower() not in seen:
            seen.add(k.lower())
            out.append(k)
    return out
