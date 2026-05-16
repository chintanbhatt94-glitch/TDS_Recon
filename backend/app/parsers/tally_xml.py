"""Tally Prime XML export parser.

Tally Prime exports vouchers via:
  Gateway of Tally → Display More Reports → Daybook → Alt+E → XML

The XML envelope looks like:
<ENVELOPE>
  <HEADER>...</HEADER>
  <BODY>
    <IMPORTDATA>
      <REQUESTDESC>...</REQUESTDESC>
      <REQUESTDATA>
        <TALLYMESSAGE>
          <VOUCHER>...</VOUCHER>
        </TALLYMESSAGE>
        ...
      </REQUESTDATA>
    </IMPORTDATA>
  </BODY>
</ENVELOPE>

Each VOUCHER contains ledger entries with TDS info under
<ALLLEDGERENTRIES.LIST> blocks. TDS-related ledgers are identified by their
name pattern OR by Tally's TDS feature flags on the master ledger.

This parser focuses on **deduction events** — payment / journal vouchers where
a TDS ledger is credited.
"""
from __future__ import annotations
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import List, Optional, Dict
from lxml import etree

log = logging.getLogger(__name__)


# ---------- Heuristics ----------
TDS_LEDGER_HINTS = (
    "tds", "tax deducted", "194", "192", "income tax payable",
)

# Maps loose section text → canonical code
SECTION_PATTERNS = [
    (re.compile(r"\b194\s*c\b", re.I), "194C"),
    (re.compile(r"\b194\s*j\b", re.I), "194J"),
    (re.compile(r"\b194\s*h\b", re.I), "194H"),
    (re.compile(r"\b194\s*i\s*b\b", re.I), "194IB"),
    (re.compile(r"\b194\s*i\b", re.I), "194I"),
    (re.compile(r"\b194\s*a\b", re.I), "194A"),
    (re.compile(r"\b194\s*q\b", re.I), "194Q"),
    (re.compile(r"\b194\s*d\b", re.I), "194D"),
    (re.compile(r"\b194\s*n\b", re.I), "194N"),
    (re.compile(r"\b194\s*b\b", re.I), "194B"),
    (re.compile(r"\b192\b", re.I), "192"),
    (re.compile(r"\b195\b", re.I), "195"),
    (re.compile(r"\b194\b", re.I), "194"),
]


@dataclass
class ParsedLedgerEntry:
    ledger_name: str
    amount: Decimal
    is_debit: bool


@dataclass
class ParsedVoucher:
    voucher_type: str
    voucher_no: str
    voucher_date: date
    narration: str
    party_ledger: Optional[str] = None
    party_pan: Optional[str] = None
    entries: List[ParsedLedgerEntry] = field(default_factory=list)

    @property
    def is_tds_voucher(self) -> bool:
        return any(self._looks_tds(e.ledger_name) for e in self.entries)

    @staticmethod
    def _looks_tds(name: str) -> bool:
        n = name.lower()
        return any(h in n for h in TDS_LEDGER_HINTS)


@dataclass
class ParsedTdsTransaction:
    """Normalised output ready for DB insert."""
    voucher_type: str
    voucher_no: str
    voucher_date: date
    narration: str
    party_name: str
    party_pan: Optional[str]
    section_code: Optional[str]
    gross_amount: Decimal     # base expense / payment to party
    tds_amount: Decimal       # tax deducted
    rate_applied: Optional[Decimal]
    tds_ledger_name: str


# ---------- Helpers ----------
def _to_decimal(text: Optional[str]) -> Decimal:
    """Tally amounts: '-1000.00' for debits, '1000.00' for credits in some exports;
    others use ISCREDIT/ISDEEMEDPOSITIVE flags. Returns absolute value here."""
    if not text:
        return Decimal("0")
    try:
        return abs(Decimal(text.strip().replace(",", "")))
    except (InvalidOperation, AttributeError):
        return Decimal("0")


def _parse_tally_date(text: Optional[str]) -> Optional[date]:
    """Tally date format: YYYYMMDD."""
    if not text or len(text.strip()) != 8:
        return None
    try:
        return datetime.strptime(text.strip(), "%Y%m%d").date()
    except ValueError:
        return None


def _extract_text(elem, tag: str, default: str = "") -> str:
    child = elem.find(tag)
    return (child.text or default).strip() if child is not None and child.text else default


def _detect_section(text: str) -> Optional[str]:
    for pattern, code in SECTION_PATTERNS:
        if pattern.search(text):
            return code
    return None


# ---------- Main parser ----------
class TallyXmlParser:
    """Stream-parses Tally Prime XML and yields TDS-relevant transactions."""

    def __init__(self):
        self.errors: List[Dict] = []
        self.vouchers_seen = 0
        self.vouchers_tds = 0

    def parse_file(self, path: str) -> List[ParsedTdsTransaction]:
        with open(path, "rb") as fp:
            return self.parse_stream(fp)

    def parse_stream(self, fp) -> List[ParsedTdsTransaction]:
        transactions: List[ParsedTdsTransaction] = []

        # Use iterparse for memory efficiency on large exports
        context = etree.iterparse(fp, events=("end",), tag="VOUCHER", recover=True)

        for _, voucher_elem in context:
            self.vouchers_seen += 1
            try:
                parsed = self._parse_voucher(voucher_elem)
                if parsed and parsed.is_tds_voucher:
                    self.vouchers_tds += 1
                    txns = self._extract_tds_txns(parsed)
                    transactions.extend(txns)
            except Exception as e:
                self.errors.append({
                    "voucher_no": _extract_text(voucher_elem, "VOUCHERNUMBER"),
                    "error": str(e),
                })
                log.warning("Failed to parse voucher: %s", e)
            finally:
                # Free memory
                voucher_elem.clear()
                while voucher_elem.getprevious() is not None:
                    del voucher_elem.getparent()[0]

        return transactions

    def _parse_voucher(self, v) -> Optional[ParsedVoucher]:
        vdate = _parse_tally_date(_extract_text(v, "DATE"))
        if not vdate:
            return None

        voucher = ParsedVoucher(
            voucher_type=_extract_text(v, "VOUCHERTYPENAME") or v.get("VCHTYPE", ""),
            voucher_no=_extract_text(v, "VOUCHERNUMBER"),
            voucher_date=vdate,
            narration=_extract_text(v, "NARRATION"),
            party_ledger=_extract_text(v, "PARTYLEDGERNAME") or None,
        )

        # Ledger entries - Tally uses ALLLEDGERENTRIES.LIST
        for le in v.findall(".//ALLLEDGERENTRIES.LIST"):
            ledger = _extract_text(le, "LEDGERNAME")
            amount = _to_decimal(_extract_text(le, "AMOUNT"))
            is_deemed_positive = _extract_text(le, "ISDEEMEDPOSITIVE").lower() == "yes"
            # ISDEEMEDPOSITIVE='Yes' means debit (in Tally semantics)
            is_debit = is_deemed_positive
            voucher.entries.append(ParsedLedgerEntry(ledger, amount, is_debit))

        # Try to extract PAN from party ledger details if embedded
        for pan_node in v.iter("INCOMETAXNUMBER"):
            if pan_node.text:
                voucher.party_pan = pan_node.text.strip().upper()
                break

        return voucher

    def _extract_tds_txns(self, vch: ParsedVoucher) -> List[ParsedTdsTransaction]:
        """A TDS voucher typically has:
          - one expense / party ledger (debit, gross)
          - one TDS payable ledger (credit, tax)
          - one party ledger (credit, net) — or party is the debit side in payments
        We detect the TDS leg, then attribute it to the expense leg.
        """
        tds_legs = [e for e in vch.entries if ParsedVoucher._looks_tds(e.ledger_name)]
        if not tds_legs:
            return []

        # Heuristic: largest non-TDS debit is the expense / gross amount
        non_tds_debits = [e for e in vch.entries
                          if e.is_debit and not ParsedVoucher._looks_tds(e.ledger_name)]
        gross_amount = max((e.amount for e in non_tds_debits), default=Decimal("0"))

        results = []
        for tds_leg in tds_legs:
            section = _detect_section(tds_leg.ledger_name) or _detect_section(vch.narration)
            tds_amt = tds_leg.amount
            rate = None
            if gross_amount > 0:
                rate = (tds_amt / gross_amount * Decimal(100)).quantize(Decimal("0.01"))

            results.append(ParsedTdsTransaction(
                voucher_type=vch.voucher_type,
                voucher_no=vch.voucher_no,
                voucher_date=vch.voucher_date,
                narration=vch.narration,
                party_name=vch.party_ledger or "UNKNOWN",
                party_pan=vch.party_pan,
                section_code=section,
                gross_amount=gross_amount,
                tds_amount=tds_amt,
                rate_applied=rate,
                tds_ledger_name=tds_leg.ledger_name,
            ))
        return results
