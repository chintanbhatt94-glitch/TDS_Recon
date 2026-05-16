"""Indian Financial Year + TDS quarterly due-date helpers."""
from datetime import date


def fy_of(d: date) -> str:
    """Return Indian FY in 'YYYY-YY' for a given date. April–March."""
    if d.month >= 4:
        start = d.year
    else:
        start = d.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def quarter_of(d: date) -> str:
    """Return Q1..Q4 (Apr-Jun, Jul-Sep, Oct-Dec, Jan-Mar)."""
    if d.month in (4, 5, 6):
        return "Q1"
    if d.month in (7, 8, 9):
        return "Q2"
    if d.month in (10, 11, 12):
        return "Q3"
    return "Q4"


def quarter_bounds(fy: str, quarter: str) -> tuple[date, date]:
    """Return (start, end) dates for given FY + quarter."""
    start_year = int(fy.split("-")[0])
    bounds = {
        "Q1": (date(start_year, 4, 1),     date(start_year, 6, 30)),
        "Q2": (date(start_year, 7, 1),     date(start_year, 9, 30)),
        "Q3": (date(start_year, 10, 1),    date(start_year, 12, 31)),
        "Q4": (date(start_year + 1, 1, 1), date(start_year + 1, 3, 31)),
    }
    return bounds[quarter]


def return_due_date(fy: str, quarter: str, form_type: str = "26Q") -> date:
    """Due dates per Rule 31A for FY 2025-26 (statutory):
       Q1: 31 July
       Q2: 31 October
       Q3: 31 January (next year)
       Q4: 31 May (next year)
       Note: 24Q Q4 also 31 May.
    """
    start_year = int(fy.split("-")[0])
    return {
        "Q1": date(start_year,     7, 31),
        "Q2": date(start_year,    10, 31),
        "Q3": date(start_year + 1, 1, 31),
        "Q4": date(start_year + 1, 5, 31),
    }[quarter]


def payment_due_date(deduction_date: date) -> date:
    """TDS payment due date:
      - Deductions in March (Q4 closing): due 30 April
      - Other months: due 7th of next month
    """
    from calendar import monthrange
    if deduction_date.month == 3:
        return date(deduction_date.year, 4, 30)
    # 7th of next month
    nxt_month = deduction_date.month + 1
    nxt_year = deduction_date.year
    if nxt_month > 12:
        nxt_month = 1
        nxt_year += 1
    return date(nxt_year, nxt_month, 7)
