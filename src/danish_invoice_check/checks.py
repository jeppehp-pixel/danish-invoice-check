"""The rules. A finding is something a person should look at, not a verdict."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .parser import Invoice

HIGH, MEDIUM, LOW = "HIGH", "MEDIUM", "LOW"
_ORDER = {HIGH: 0, MEDIUM: 1, LOW: 2}

ROUNDING = Decimal("1.00")  # DKK. Rounding differences should not raise findings.
VAT_RATE = Decimal("0.25")
SAME_AMOUNT_DAYS = 7  # Less than a month, so monthly subscriptions pass.


@dataclass(frozen=True)
class Finding:
    level: str
    file: str
    code: str
    message: str


def supplier(invoice: Invoice, own_cvr: str | None) -> str | None:
    """Return the supplier's CVR number, or None if it is ambiguous."""
    others = [c for c in invoice.cvr if c != own_cvr]
    return others[0] if len(others) == 1 else None


def _dkk(amount: Decimal) -> str:
    return f"DKK {amount:,.2f}"


def _check_fields(inv: Invoice, own_cvr: str | None) -> Iterator[Finding]:
    others = [c for c in inv.cvr if c != own_cvr]
    if not others:
        yield Finding(MEDIUM, inv.file, "missing-cvr", "No supplier CVR number found")
    elif len(others) > 1:
        yield Finding(MEDIUM, inv.file, "multiple-cvr",
                      f"Several CVR numbers ({', '.join(others)}). Pass yours with --own-cvr")
    if inv.number is None:
        yield Finding(MEDIUM, inv.file, "missing-number", "No invoice number found")
    if inv.date is None:
        yield Finding(MEDIUM, inv.file, "missing-date", "No invoice date found")
    if inv.total is None:
        yield Finding(MEDIUM, inv.file, "missing-total", "No total amount found")
    if not inv.accounts and not inv.credit_note:
        yield Finding(LOW, inv.file, "missing-account",
                      "No bank account found, so it was not checked")


def _check_vat(inv: Invoice) -> Iterator[Finding]:
    if inv.total is None:
        return
    if inv.subtotal is None or inv.vat is None:
        yield Finding(LOW, inv.file, "vat-not-checked",
                      "Subtotal or VAT amount not found, so VAT was not checked")
        return
    subtotal, vat, total = abs(inv.subtotal), abs(inv.vat), abs(inv.total)
    if abs(subtotal + vat - total) > ROUNDING:
        yield Finding(HIGH, inv.file, "sum-mismatch",
                      f"{_dkk(subtotal)} + VAT {_dkk(vat)} is {_dkk(subtotal + vat)}, "
                      f"but the total is {_dkk(total)}")
    if abs(subtotal * VAT_RATE - vat) > ROUNDING:
        yield Finding(MEDIUM, inv.file, "vat-not-25",
                      f"VAT is {_dkk(vat)}, but 25% is {_dkk(subtotal * VAT_RATE)}. "
                      "This can be correct if some items are VAT exempt")


def _check_duplicate(inv: Invoice, cvr: str | None, earlier: list[Invoice],
                     own_cvr: str | None) -> Iterator[Finding]:
    for other in earlier:
        if other.sha256 == inv.sha256:
            yield Finding(HIGH, inv.file, "same-file", f"Identical to {other.file}")
            return
    same_supplier = [o for o in earlier if cvr and supplier(o, own_cvr) == cvr]
    for other in same_supplier:
        if (inv.number and other.number == inv.number
                and other.credit_note == inv.credit_note):
            yield Finding(HIGH, inv.file, "same-number",
                          f"Invoice number {inv.number} from CVR {cvr} "
                          f"is also in {other.file}")
            return
    for other in same_supplier:
        if (inv.total is not None and other.total == inv.total and inv.date and other.date
                and not inv.credit_note and not other.credit_note
                and abs((inv.date - other.date).days) <= SAME_AMOUNT_DAYS):
            yield Finding(MEDIUM, inv.file, "same-amount",
                          f"Same amount ({_dkk(inv.total)}) from the same supplier "
                          f"within {SAME_AMOUNT_DAYS} days of {other.file}")
            return


def _check_account(inv: Invoice, cvr: str | None, earlier: list[Invoice],
                   own_cvr: str | None) -> Iterator[Finding]:
    if not cvr or not inv.accounts:
        return
    known: set[str] = set()
    for other in earlier:
        if supplier(other, own_cvr) == cvr:
            known |= other.accounts
    new = ", ".join(sorted(inv.accounts - known))
    if not known:
        yield Finding(LOW, inv.file, "first-account",
                      f"First bank account seen for CVR {cvr}: {new}")
    elif new:
        yield Finding(HIGH, inv.file, "changed-account",
                      f"New bank account for CVR {cvr}: {new} "
                      f"(known: {', '.join(sorted(known))}). Call the supplier on a "
                      "number you already have")


def check(invoices: Iterable[Invoice], history: Iterable[Invoice] = (),
          own_cvr: str | None = None) -> list[Finding]:
    """Check invoices against the history and each other, oldest first."""
    earlier = list(history)
    # An approved file that is still in the folder is not a duplicate of itself.
    approved = {(h.file, h.sha256) for h in earlier}
    pending = [i for i in invoices if (i.file, i.sha256) not in approved]
    pending.sort(key=lambda i: (i.date or date.max, i.file))

    findings: list[Finding] = []
    for inv in pending:
        cvr = supplier(inv, own_cvr)
        findings += _check_duplicate(inv, cvr, earlier, own_cvr)
        if inv.has_text:
            findings += _check_fields(inv, own_cvr)
            findings += _check_vat(inv)
            findings += _check_account(inv, cvr, earlier, own_cvr)
        else:
            findings.append(Finding(HIGH, inv.file, "unreadable",
                                    "No readable text (scanned, locked or damaged). "
                                    "Check it by hand"))
        earlier.append(inv)
    return sorted(findings, key=lambda f: (_ORDER[f.level], f.file, f.code))
