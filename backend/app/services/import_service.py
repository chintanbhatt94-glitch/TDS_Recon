"""Import service — orchestrates Tally parsing → vendor upsert → tds_entry insert."""
from __future__ import annotations
import hashlib
import logging
from decimal import Decimal
from typing import List
from uuid import UUID
from sqlalchemy.orm import Session

from app.models import ImportBatch, Vendor, TdsEntry, Client
from app.parsers.tally_xml import TallyXmlParser, ParsedTdsTransaction
from app.parsers.tally_excel import TallyExcelParser
from app.services.fy_utils import fy_of, quarter_of
from app.services.pan_validator import is_valid_pan_format

log = logging.getLogger(__name__)


class ImportError_(Exception):
    pass


class ImportService:
    def __init__(self, db: Session, firm_id: UUID, client_id: UUID, uploaded_by: UUID):
        self.db = db
        self.firm_id = firm_id
        self.client_id = client_id
        self.uploaded_by = uploaded_by

    def import_file(self, filename: str, content: bytes) -> ImportBatch:
        client = self.db.query(Client).filter(
            Client.id == self.client_id, Client.firm_id == self.firm_id
        ).first()
        if not client:
            raise ImportError_("Client not found or not in your firm")

        file_hash = hashlib.sha256(content).hexdigest()

        # Idempotency check
        dup = self.db.query(ImportBatch).filter(
            ImportBatch.client_id == self.client_id,
            ImportBatch.file_hash == file_hash,
        ).first()
        if dup:
            log.info("Duplicate upload — returning existing batch %s", dup.id)
            return dup

        ext = filename.lower().rsplit(".", 1)[-1]
        if ext == "xml":
            source, parser = "tally_xml", TallyXmlParser()
            from io import BytesIO
            transactions = parser.parse_stream(BytesIO(content))
            parse_errors = parser.errors
        elif ext in ("xlsx", "xls"):
            source, parser = "tally_excel", TallyExcelParser()
            transactions = parser.parse_bytes(content, filename)
            parse_errors = parser.errors
        elif ext == "csv":
            source, parser = "tally_csv", TallyExcelParser()
            transactions = parser.parse_bytes(content, filename)
            parse_errors = parser.errors
        else:
            raise ImportError_(f"Unsupported file extension: .{ext}")

        # Determine FY/quarter from voucher dates (use median date for stability)
        if not transactions:
            raise ImportError_("No TDS transactions found in file")
        sorted_dates = sorted(t.voucher_date for t in transactions)
        median = sorted_dates[len(sorted_dates) // 2]
        fy = fy_of(median)

        batch = ImportBatch(
            firm_id=self.firm_id,
            client_id=self.client_id,
            fy=fy,
            quarter=None,    # multiple quarters possible in single import
            source=source,
            source_filename=filename,
            file_hash=file_hash,
            file_size_bytes=len(content),
            status="parsing",
            rows_total=len(transactions),
            uploaded_by=self.uploaded_by,
            error_log={"parse_errors": parse_errors},
        )
        self.db.add(batch)
        self.db.flush()

        imported, failed = 0, 0
        for txn in transactions:
            try:
                self._upsert_transaction(batch, txn)
                imported += 1
            except Exception as e:
                log.exception("Insert failed for voucher %s", txn.voucher_no)
                failed += 1
                batch.error_log.setdefault("insert_errors", []).append({
                    "voucher_no": txn.voucher_no,
                    "error": str(e),
                })

        batch.rows_imported = imported
        batch.rows_failed = failed
        batch.status = "committed" if failed == 0 else "parsed"
        from sqlalchemy.sql import func as sqlfunc
        batch.committed_at = sqlfunc.now()
        self.db.commit()
        self.db.refresh(batch)
        return batch

    def _upsert_transaction(self, batch: ImportBatch, txn: ParsedTdsTransaction):
        # Vendor upsert by tally_ledger_name
        vendor = self.db.query(Vendor).filter(
            Vendor.client_id == self.client_id,
            Vendor.tally_ledger_name == txn.party_name,
        ).first()
        if not vendor:
            vendor = Vendor(
                client_id=self.client_id,
                tally_ledger_name=txn.party_name,
                pan=txn.party_pan if is_valid_pan_format(txn.party_pan or "") else txn.party_pan,
                pan_status="valid" if is_valid_pan_format(txn.party_pan or "") else
                           ("not_provided" if not txn.party_pan else "invalid"),
            )
            self.db.add(vendor)
            self.db.flush()
        elif txn.party_pan and not vendor.pan:
            vendor.pan = txn.party_pan
            vendor.pan_status = "valid" if is_valid_pan_format(txn.party_pan) else "invalid"

        # Deductible = gross (simplified; refinements for GST exclusion can be added later)
        deductible = txn.gross_amount or txn.tds_amount

        entry = TdsEntry(
            firm_id=self.firm_id,
            client_id=self.client_id,
            import_batch_id=batch.id,
            vendor_id=vendor.id,
            fy=batch.fy,
            quarter=quarter_of(txn.voucher_date),
            voucher_type=txn.voucher_type,
            voucher_no=txn.voucher_no,
            voucher_date=txn.voucher_date,
            narration=txn.narration,
            section_code=txn.section_code or "UNKNOWN",
            nature_of_payment=txn.tds_ledger_name,
            gross_amount=deductible,
            deductible_amount=deductible,
            rate_applied=txn.rate_applied or Decimal("0"),
            tds_deducted=txn.tds_amount,
            deduction_date=txn.voucher_date,    # default; refined when challan-matched
            vendor_pan_snapshot=txn.party_pan,
            vendor_name_snapshot=txn.party_name,
        )
        self.db.add(entry)
