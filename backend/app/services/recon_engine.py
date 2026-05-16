"""TDS Reconciliation Engine.

Compares deducted TDS against:
  - Section rule rate (short/excess deduction)
  - Vendor PAN validity (no-PAN → 20%% rate trigger)
  - Threshold applicability
  - Challan deposit (payment timing, utilisation)
  - Late payment interest u/s 201(1A)

Outputs ReconFinding rows that the dashboard surfaces.

Severity guide:
  critical → blocks return filing (e.g. invalid PAN with high amount)
  error    → must fix before filing (short deduction, missing challan)
  warning  → fix recommended (rate variance < 0.5%%)
  info     → informational (threshold near, etc.)
"""
from __future__ import annotations
import logging
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import List, Dict
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import func, and_

from app.models import (
    Client, TdsEntry, Challan, TdsSectionRule, ReconRun, ReconFinding, AppUser,
)
from app.services.pan_validator import classify_pan_issue, is_valid_pan_format
from app.services.fy_utils import payment_due_date, quarter_bounds

log = logging.getLogger(__name__)

# Tolerance for rate comparison (paise rounding)
RATE_TOL = Decimal("0.05")
AMOUNT_TOL = Decimal("1.00")
INTEREST_RATE_LATE_DEDUCTION = Decimal("0.01")   # 1%% per month u/s 201(1A)(i)
INTEREST_RATE_LATE_PAYMENT = Decimal("0.015")    # 1.5%% per month u/s 201(1A)(ii)


@dataclass
class FindingDraft:
    finding_code: str
    severity: str    # info|warning|error|critical
    title: str
    detail: str
    suggested_fix: str
    tds_entry_id: UUID | None = None
    challan_id: UUID | None = None
    metadata: Dict | None = None


class ReconciliationEngine:
    def __init__(self, db: Session, firm_id: UUID, client_id: UUID,
                 fy: str, quarter: str | None = None,
                 triggered_by: UUID | None = None):
        self.db = db
        self.firm_id = firm_id
        self.client_id = client_id
        self.fy = fy
        self.quarter = quarter
        self.triggered_by = triggered_by

        # Cache section rules
        rules = db.query(TdsSectionRule).filter(TdsSectionRule.fy == fy).all()
        self._rule_map: Dict[str, List[TdsSectionRule]] = {}
        for r in rules:
            self._rule_map.setdefault(r.section_code, []).append(r)

    # ------------------------------------------------------------------
    def run(self) -> ReconRun:
        run = ReconRun(
            firm_id=self.firm_id, client_id=self.client_id,
            fy=self.fy, quarter=self.quarter, triggered_by=self.triggered_by,
        )
        self.db.add(run)
        self.db.flush()

        entries = self._load_entries()
        all_findings: List[FindingDraft] = []

        for entry in entries:
            all_findings.extend(self._check_pan(entry))
            all_findings.extend(self._check_rate_and_section(entry))
            all_findings.extend(self._check_payment_timing(entry))

        # Cross-entry checks (run once)
        all_findings.extend(self._check_challan_utilisation(entries))
        all_findings.extend(self._check_duplicate_entries(entries))

        # Severity counts for summary
        severity_counts = {"info": 0, "warning": 0, "error": 0, "critical": 0}
        code_counts: Dict[str, int] = {}
        for f in all_findings:
            severity_counts[f.severity] += 1
            code_counts[f.finding_code] = code_counts.get(f.finding_code, 0) + 1

            self.db.add(ReconFinding(
                recon_run_id=run.id,
                client_id=self.client_id,
                tds_entry_id=f.tds_entry_id,
                challan_id=f.challan_id,
                finding_code=f.finding_code,
                severity=f.severity,
                title=f.title,
                detail=f.detail,
                suggested_fix=f.suggested_fix,
                metadata_json=f.metadata,
            ))

        run.completed_at = func.now()
        run.entries_checked = len(entries)
        run.findings_count = len(all_findings)
        run.summary = {
            "by_severity": severity_counts,
            "by_code": code_counts,
        }
        self.db.commit()
        self.db.refresh(run)
        return run

    # ------------------------------------------------------------------
    def _load_entries(self) -> List[TdsEntry]:
        q = self.db.query(TdsEntry).filter(
            TdsEntry.client_id == self.client_id,
            TdsEntry.fy == self.fy,
            TdsEntry.is_corrected.is_(False),
        )
        if self.quarter:
            q = q.filter(TdsEntry.quarter == self.quarter)
        return q.all()

    # ------------------------------------------------------------------
    def _check_pan(self, e: TdsEntry) -> List[FindingDraft]:
        out = []
        issue = classify_pan_issue(e.vendor_pan_snapshot)
        if issue == "missing":
            out.append(FindingDraft(
                finding_code="PAN_MISSING",
                severity="critical",
                title=f"Vendor PAN missing — voucher {e.voucher_no}",
                detail=(f"Vendor '{e.vendor_name_snapshot}' has no PAN on record. "
                        f"TDS must be deducted at 20%% (Sec 206AA) when PAN is unavailable."),
                suggested_fix="Obtain PAN from vendor; if unavailable, ensure deduction is at 20% "
                              "and report under PANNOTAVBL in 26Q Annexure.",
                tds_entry_id=e.id,
                metadata={"vendor_name": e.vendor_name_snapshot},
            ))
        elif issue in ("wrong_length", "malformed", "invalid_entity_char"):
            out.append(FindingDraft(
                finding_code="PAN_INVALID_FORMAT",
                severity="error",
                title=f"Invalid PAN format: {e.vendor_pan_snapshot}",
                detail=f"PAN '{e.vendor_pan_snapshot}' fails format validation ({issue}).",
                suggested_fix="Re-verify PAN with vendor; correct in Tally master and re-import.",
                tds_entry_id=e.id,
                metadata={"pan": e.vendor_pan_snapshot, "issue": issue},
            ))
        return out

    # ------------------------------------------------------------------
    def _check_rate_and_section(self, e: TdsEntry) -> List[FindingDraft]:
        out = []
        if not e.section_code:
            out.append(FindingDraft(
                finding_code="SECTION_MISSING",
                severity="error",
                title=f"TDS section not identified — voucher {e.voucher_no}",
                detail="Could not infer the TDS section from the ledger name or narration.",
                suggested_fix="Set the correct TDS Nature of Payment on the Tally ledger master "
                              "and re-import this voucher.",
                tds_entry_id=e.id,
            ))
            return out

        rules = self._rule_map.get(e.section_code, [])
        if not rules:
            out.append(FindingDraft(
                finding_code="SECTION_UNKNOWN",
                severity="warning",
                title=f"Section {e.section_code} has no rule for FY {self.fy}",
                detail=f"No rate table entry found for section {e.section_code}.",
                suggested_fix=f"Update tds_section_rule table for FY {self.fy} or correct the section code.",
                tds_entry_id=e.id,
            ))
            return out

        # Pick the rule that best matches (first match — refine for individual/non-individual later)
        rule = rules[0]
        pan_ok = is_valid_pan_format(e.vendor_pan_snapshot)
        expected_rate = rule.rate_with_pan if pan_ok else rule.rate_without_pan

        rate_diff = abs(Decimal(e.rate_applied) - expected_rate)
        if rate_diff > RATE_TOL:
            is_short = e.rate_applied < expected_rate
            out.append(FindingDraft(
                finding_code="SHORT_DEDUCTION" if is_short else "EXCESS_DEDUCTION",
                severity="error" if is_short else "warning",
                title=(f"{'Short' if is_short else 'Excess'} deduction on voucher {e.voucher_no}: "
                       f"applied {e.rate_applied}%% vs expected {expected_rate}%%"),
                detail=(f"Section {e.section_code}, PAN {'present' if pan_ok else 'missing/invalid'}, "
                        f"gross ₹{e.gross_amount}, TDS deducted ₹{e.tds_deducted}."),
                suggested_fix=(
                    f"Pass a debit note / adjustment journal for shortfall of "
                    f"₹{((expected_rate - e.rate_applied) * e.gross_amount / 100).quantize(Decimal('0.01'))} "
                    f"and deposit before filing return."
                ) if is_short else "Verify whether vendor needs surcharge/cess applied; if not, claim refund through return.",
                tds_entry_id=e.id,
                metadata={
                    "section": e.section_code,
                    "expected_rate": str(expected_rate),
                    "applied_rate": str(e.rate_applied),
                    "pan_ok": pan_ok,
                },
            ))

        # Threshold check (single payment)
        if rule.threshold_single and e.gross_amount < rule.threshold_single:
            out.append(FindingDraft(
                finding_code="THRESHOLD_BELOW_LIMIT",
                severity="info",
                title=f"Deduction made below single-payment threshold for {e.section_code}",
                detail=(f"Gross ₹{e.gross_amount} is below the per-transaction threshold "
                        f"₹{rule.threshold_single}. Verify whether aggregate threshold is breached."),
                suggested_fix="If aggregate annual payments cross the threshold, deduction is correct; "
                              "otherwise this may be an excess deduction.",
                tds_entry_id=e.id,
            ))
        return out

    # ------------------------------------------------------------------
    def _check_payment_timing(self, e: TdsEntry) -> List[FindingDraft]:
        out = []
        if not e.payment_date:
            out.append(FindingDraft(
                finding_code="TDS_NOT_PAID",
                severity="critical",
                title=f"TDS deducted but not deposited — voucher {e.voucher_no}",
                detail=f"₹{e.tds_deducted} deducted on {e.deduction_date} has no challan linked.",
                suggested_fix="Deposit TDS via challan ITNS 281 and link to this entry.",
                tds_entry_id=e.id,
            ))
            return out

        due = payment_due_date(e.deduction_date)
        if e.payment_date > due:
            # 1.5%% per month or part of month, from deduction date to payment date
            delta_days = (e.payment_date - e.deduction_date).days
            months = max(1, (delta_days + 29) // 30)
            interest = (Decimal(e.tds_deducted) * INTEREST_RATE_LATE_PAYMENT * months).quantize(Decimal("0.01"))
            out.append(FindingDraft(
                finding_code="LATE_PAYMENT_INTEREST",
                severity="error",
                title=f"Late deposit — interest u/s 201(1A) payable: ₹{interest}",
                detail=(f"Deducted {e.deduction_date}, due {due}, deposited {e.payment_date} "
                        f"({months} month(s) at 1.5%%)."),
                suggested_fix=f"Pay interest of ₹{interest} via separate challan before filing return.",
                tds_entry_id=e.id,
                metadata={"months": months, "interest": str(interest),
                          "due_date": due.isoformat(),
                          "payment_date": e.payment_date.isoformat()},
            ))

        # Late *deduction* — voucher_date earlier than deduction_date by > 30 days
        if e.voucher_date and (e.deduction_date - e.voucher_date).days > 30:
            delta = (e.deduction_date - e.voucher_date).days
            months = max(1, (delta + 29) // 30)
            interest = (Decimal(e.tds_deducted) * INTEREST_RATE_LATE_DEDUCTION * months).quantize(Decimal("0.01"))
            out.append(FindingDraft(
                finding_code="LATE_DEDUCTION_INTEREST",
                severity="warning",
                title=f"Late deduction — interest u/s 201(1A)(i): ₹{interest}",
                detail=(f"Invoice booked {e.voucher_date}, TDS deducted {e.deduction_date} "
                        f"({months} month(s) at 1%%)."),
                suggested_fix="Pay interest at 1% per month for the late deduction period.",
                tds_entry_id=e.id,
            ))
        return out

    # ------------------------------------------------------------------
    def _check_challan_utilisation(self, entries: List[TdsEntry]) -> List[FindingDraft]:
        out = []
        # Aggregate TDS attributed to each challan
        attributed: Dict[UUID, Decimal] = {}
        for e in entries:
            if e.challan_id:
                attributed[e.challan_id] = attributed.get(e.challan_id, Decimal("0")) + Decimal(e.tds_deducted)

        challans = self.db.query(Challan).filter(
            Challan.client_id == self.client_id,
            Challan.fy == self.fy,
        ).all()

        for ch in challans:
            used = attributed.get(ch.id, Decimal("0"))
            available = Decimal(ch.tds_amount)
            if used > available + AMOUNT_TOL:
                out.append(FindingDraft(
                    finding_code="CHALLAN_OVER_UTILISED",
                    severity="critical",
                    title=f"Challan {ch.bsr_code}/{ch.challan_serial_no} over-utilised by ₹{used - available}",
                    detail=f"Challan TDS amount ₹{available}, attributed to entries: ₹{used}.",
                    suggested_fix="Either deposit a top-up challan or remove the excess attribution.",
                    challan_id=ch.id,
                    metadata={"available": str(available), "used": str(used)},
                ))
            elif used + AMOUNT_TOL < available:
                unused = available - used
                out.append(FindingDraft(
                    finding_code="CHALLAN_UNUTILISED",
                    severity="info",
                    title=f"Challan has unutilised balance ₹{unused}",
                    detail=f"Challan {ch.bsr_code} dated {ch.challan_date} has ₹{unused} unused.",
                    suggested_fix="Attribute remaining balance to other deductions in the same quarter, "
                                  "or carry forward to next quarter (correction return needed if already filed).",
                    challan_id=ch.id,
                    metadata={"unused": str(unused)},
                ))

            # Wrong assessment year check (FY 2025-26 → AY 2026-27)
            expected_ay = f"{int(self.fy.split('-')[0]) + 1}-{int(self.fy.split('-')[0]) + 2 - 2000}"
            if ch.assessment_year != expected_ay:
                out.append(FindingDraft(
                    finding_code="CHALLAN_WRONG_AY",
                    severity="error",
                    title=f"Challan AY mismatch: {ch.assessment_year} vs expected {expected_ay}",
                    detail=f"FY {self.fy} deductions belong to AY {expected_ay}.",
                    suggested_fix="Raise OLTAS correction request for assessment year on the challan.",
                    challan_id=ch.id,
                ))
        return out

    # ------------------------------------------------------------------
    def _check_duplicate_entries(self, entries: List[TdsEntry]) -> List[FindingDraft]:
        """Same voucher_no + same vendor + same amount = probable duplicate import."""
        out = []
        seen: Dict[tuple, TdsEntry] = {}
        for e in entries:
            key = (e.voucher_no, e.vendor_pan_snapshot, e.gross_amount, e.tds_deducted, e.section_code)
            if e.voucher_no and key in seen:
                first = seen[key]
                out.append(FindingDraft(
                    finding_code="DUPLICATE_ENTRY",
                    severity="warning",
                    title=f"Possible duplicate entry — voucher {e.voucher_no}",
                    detail=(f"Two entries match on voucher#, vendor PAN, gross, TDS and section. "
                            f"First seen on {first.voucher_date}, duplicate on {e.voucher_date}."),
                    suggested_fix="Verify in Tally; if duplicate, mark one for deletion before recon.",
                    tds_entry_id=e.id,
                    metadata={"first_entry_id": str(first.id)},
                ))
            else:
                seen[key] = e
        return out
