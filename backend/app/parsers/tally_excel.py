"""Tally Excel/CSV import — handles the common "Daybook" export format
and a flexible column-mapper for variations.

Recognised columns (case-insensitive, fuzzy):
  Date / Voucher Date
  Voucher Type
  Voucher No / Voucher Number
  Particulars / Party
  PAN
  Section
  Gross / Amount / Debit
  TDS / TDS Amount
  Rate
  Narration
"""
from __future__ import annotations
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import List, Optional, Dict, Tuple
from io import BytesIO
import pandas as pd

from app.parsers.tally_xml import ParsedTdsTransaction, _detect_section


COLUMN_ALIASES: Dict[str, Tuple[str, ...]] = {
    "voucher_date": ("date", "voucher date", "vch date", "dt"),
    "voucher_type": ("voucher type", "vch type", "type"),
    "voucher_no":   ("voucher no", "voucher number", "vch no", "vch no.", "voucher #"),
    "party_name":   ("particulars", "party", "party name", "ledger", "vendor"),
    "party_pan":    ("pan", "pan no", "vendor pan", "party pan", "pan number"),
    "section_code": ("section", "tds section", "sec"),
    "gross_amount": ("gross", "gross amount", "amount", "debit", "expense", "bill amount"),
    "tds_amount":   ("tds", "tds amount", "tax", "tax deducted"),
    "rate_applied": ("rate", "tds rate", "rate %", "rate of tds"),
    "narration":    ("narration", "remarks", "description"),
}


def _normalise(s: str) -> str:
    return re.sub(r"\s+", " ", str(s).strip().lower())


def _build_column_map(df_cols) -> Dict[str, str]:
    """Map our canonical names → actual df column name."""
    norm_cols = {_normalise(c): c for c in df_cols}
    mapping: Dict[str, str] = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in norm_cols:
                mapping[canonical] = norm_cols[alias]
                break
    return mapping


def _to_decimal(v) -> Decimal:
    if pd.isna(v) or v in ("", None):
        return Decimal("0")
    try:
        # Strip currency, commas, parens (Indian Excel sometimes uses "Cr"/"Dr")
        s = re.sub(r"[^\d.\-]", "", str(v))
        return Decimal(s) if s else Decimal("0")
    except (InvalidOperation, ValueError):
        return Decimal("0")


def _to_date(v) -> Optional[date]:
    if pd.isna(v):
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%b-%Y", "%d-%b-%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


class TallyExcelParser:
    """Parses Tally Daybook exports in Excel/CSV format into ParsedTdsTransaction list."""

    def __init__(self):
        self.errors: List[Dict] = []
        self.rows_read = 0

    def parse_bytes(self, content: bytes, filename: str) -> List[ParsedTdsTransaction]:
        if filename.lower().endswith(".csv"):
            df = pd.read_csv(BytesIO(content), dtype=str)
        else:
            df = pd.read_excel(BytesIO(content), dtype=str)
        return self._parse_df(df)

    def _parse_df(self, df: pd.DataFrame) -> List[ParsedTdsTransaction]:
        self.rows_read = len(df)
        col_map = _build_column_map(df.columns)

        required = ("voucher_date", "party_name", "tds_amount")
        missing = [r for r in required if r not in col_map]
        if missing:
            raise ValueError(
                f"Required column(s) not found in upload: {missing}. "
                f"Detected columns: {list(df.columns)}"
            )

        out: List[ParsedTdsTransaction] = []
        for idx, row in df.iterrows():
            try:
                v_date = _to_date(row.get(col_map["voucher_date"]))
                if not v_date:
                    continue
                tds_amt = _to_decimal(row.get(col_map["tds_amount"]))
                if tds_amt == 0:
                    continue   # skip non-TDS rows

                gross = _to_decimal(row.get(col_map["gross_amount"])) if "gross_amount" in col_map else Decimal("0")
                rate_val = row.get(col_map["rate_applied"]) if "rate_applied" in col_map else None
                rate = _to_decimal(rate_val) if rate_val else (
                    (tds_amt / gross * Decimal(100)).quantize(Decimal("0.01")) if gross else None
                )

                section_text = (
                    str(row.get(col_map.get("section_code"), "")) + " "
                    + str(row.get(col_map.get("narration"), ""))
                )
                section = _detect_section(section_text)

                pan = row.get(col_map.get("party_pan"))
                pan = pan.strip().upper() if isinstance(pan, str) and pan.strip() else None

                out.append(ParsedTdsTransaction(
                    voucher_type=str(row.get(col_map.get("voucher_type"), "")).strip(),
                    voucher_no=str(row.get(col_map.get("voucher_no"), "")).strip(),
                    voucher_date=v_date,
                    narration=str(row.get(col_map.get("narration"), "")).strip(),
                    party_name=str(row.get(col_map["party_name"], "UNKNOWN")).strip(),
                    party_pan=pan,
                    section_code=section,
                    gross_amount=gross,
                    tds_amount=tds_amt,
                    rate_applied=rate,
                    tds_ledger_name=str(row.get(col_map.get("section_code"), "")).strip(),
                ))
            except Exception as e:
                self.errors.append({"row": int(idx) + 2, "error": str(e)})
        return out
