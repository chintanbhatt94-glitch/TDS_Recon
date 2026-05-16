"""PAN validation utilities.

Indian PAN structure: AAAAA9999A
- chars 1-3: alphabets (series)
- char 4: entity type (P=Individual, C=Company, H=HUF, F=Firm, A=AOP,
                       T=Trust, B=BOI, L=Local Authority, J=Artificial Juridical, G=Govt)
- char 5: first letter of surname / entity name
- chars 6-9: digits (sequence)
- char 10: alphabet (check char)
"""
import re

_PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
_ENTITY_CHARS = set("PCHFATBLJG")


def is_valid_pan_format(pan: str) -> bool:
    if not pan or not isinstance(pan, str):
        return False
    pan = pan.strip().upper()
    if not _PAN_RE.match(pan):
        return False
    if pan[3] not in _ENTITY_CHARS:
        return False
    return True


def pan_entity_type(pan: str) -> str:
    if not is_valid_pan_format(pan):
        return "unknown"
    return {
        "P": "individual", "C": "company", "H": "huf", "F": "firm",
        "A": "aop", "T": "trust", "B": "boi", "L": "local_authority",
        "J": "artificial_juridical", "G": "govt",
    }.get(pan[3], "unknown")


def classify_pan_issue(pan: str | None) -> str | None:
    """Return one of: None (ok) / 'missing' / 'wrong_length' / 'malformed' / 'invalid_entity_char'."""
    if not pan or not pan.strip():
        return "missing"
    p = pan.strip().upper()
    if len(p) != 10:
        return "wrong_length"
    if not _PAN_RE.match(p):
        return "malformed"
    if p[3] not in _ENTITY_CHARS:
        return "invalid_entity_char"
    return None
