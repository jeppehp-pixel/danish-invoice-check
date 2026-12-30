"""Extract the fields the checks need from the text of a Danish PDF invoice.

A field that cannot be found is None (or empty). Nothing is ever guessed.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from pypdf import PdfReader


@dataclass(frozen=True)
class Invoice:
    file: str
    sha256: str
    has_text: bool = True
    credit_note: bool = False
    number: str | None = None
    date: date | None = None
    cvr: tuple[str, ...] = ()
    subtotal: Decimal | None = None
    vat: Decimal | None = None
    total: Decimal | None = None
    accounts: frozenset[str] = frozenset()


_AMOUNT = re.compile(
    r"(?<![\d.,])-?(?:\d{1,3}(?:[. \u00a0]\d{3})+|\d+),\d{2}(?!\d)(?!\s*%)"
)
_NUMBER = re.compile(
    r"\b(?:faktura|kreditnota|invoice)[ \t]*(?:nummer|nr|number|no)?\b\.?[ \t]*[:#]?[ \t]*"
    r"([A-Z0-9][A-Z0-9\-/]*)",
    re.I,
)
_CVR = re.compile(
    r"\b(?:CVR|SE)[ \t\-./]*(?:nummer|nr)?[ \t.:]*(?:DK)?[ \t\-]*(\d(?:[ ]?\d){7})(?![ ]?\d)",
    re.I,
)
_ACCOUNT = re.compile(
    r"\breg\b[^\d\n]{0,25}(\d{4})[^\d\n]{1,40}(\d(?:[ ]?\d){5,9})(?!\d)", re.I
)
_IBAN = re.compile(r"\bIBAN\b[^A-Z0-9\n]*([A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30})", re.I)
_FI = re.compile(r"\+(?:71|73|75)<\s*(?:\d{15,16})?\s*\+\s*(\d{8})<")

_DATE_NUMERIC = re.compile(r"\b(\d{1,2})[-./](\d{1,2})[-./](\d{4})\b")
_DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DATE_TEXT = re.compile(r"\b(\d{1,2})\.?\s+([a-z]{3,9})\.?\s+(\d{4})\b", re.I)
_MONTHS = ["jan", "feb", "mar", "apr", "maj", "jun",
           "jul", "aug", "sep", "okt", "nov", "dec"]

_EXCL_VAT = r"(?:ekskl|excl|eksl|uden)\w*\.?\s*moms"
_SUBTOTAL = re.compile(rf"\bsubtotal\b|{_EXCL_VAT}|\bmomsgrundlag\b|\bnettobeløb\b", re.I)
_VAT = re.compile(r"\bmoms(?:beløb)?\b", re.I)
_NOT_VAT = re.compile(r"ekskl|excl|eksl|uden|inkl|incl|grundlag|momsfri", re.I)
# Tried in order: the most specific label wins.
_TOTAL_DUE = re.compile(r"\bat betale\b|\btil betaling\b", re.I)
_TOTAL_INCL = re.compile(r"\b(?:total|i alt|beløb)\b.*\b(?:inkl|incl)", re.I)
_TOTAL_PLAIN = re.compile(r"\b(?:total|i alt|totalbeløb)\b", re.I)


def parse_amount(text: str) -> Decimal:
    """Parse a Danish amount such as ``1.234,56``."""
    return Decimal(re.sub(r"[. \u00a0]", "", text).replace(",", "."))


def _find_amount(lines: list[str], label: re.Pattern[str],
                 exclude: re.Pattern[str] | None = None) -> Decimal | None:
    """Return the amount on the last matching line, since totals come last."""
    for line in reversed(lines):
        if label.search(line) and not (exclude and exclude.search(line)):
            amounts = _AMOUNT.findall(line)
            if amounts:
                return parse_amount(amounts[-1])
    return None


def _find_total(lines: list[str]) -> Decimal | None:
    total = _find_amount(lines, _TOTAL_DUE)
    if total is None:
        total = _find_amount(lines, _TOTAL_INCL)
    if total is None:
        total = _find_amount(lines, _TOTAL_PLAIN, re.compile(r"moms", re.I))
    return total


def _parse_date(text: str) -> date | None:
    try:
        if m := _DATE_ISO.search(text):
            return date(int(m[1]), int(m[2]), int(m[3]))
        if m := _DATE_NUMERIC.search(text):
            return date(int(m[3]), int(m[2]), int(m[1]))
        if (m := _DATE_TEXT.search(text)) and m[2][:3].lower() in _MONTHS:
            return date(int(m[3]), _MONTHS.index(m[2][:3].lower()) + 1, int(m[1]))
    except ValueError:
        pass
    return None


def _find_date(lines: list[str]) -> date | None:
    for label in (r"\bfakturadato\b", r"\bdato\b"):
        for line in lines:
            if m := re.search(label, line, re.I):
                if found := _parse_date(line[m.end():]):
                    return found
    return None


def _find_number(text: str) -> str | None:
    for m in _NUMBER.finditer(text):
        if any(char.isdigit() for char in m[1]):
            return m[1].upper().strip("-/")
    return None


def _account(reg: str, number: str) -> str:
    return f"{reg}-{re.sub(r'[^0-9]', '', number).zfill(10)}"


def _find_accounts(text: str) -> frozenset[str]:
    accounts = {_account(m[1], m[2]) for m in _ACCOUNT.finditer(text)}
    for m in _IBAN.finditer(text):
        iban = m[1].replace(" ", "").upper()
        if iban.startswith("DK"):
            # A Danish IBAN is DK + 2 check digits + bank code + account number,
            # so it can be compared directly with a domestic account number.
            if re.match(r"DK\d{16}", iban):
                accounts.add(_account(iban[4:8], iban[8:18]))
        else:
            accounts.add(iban)
    accounts |= {f"FI-{m[1]}" for m in _FI.finditer(text)}
    return frozenset(accounts)


def parse_text(text: str, file: str = "", sha256: str = "") -> Invoice:
    """Parse text that has already been extracted from an invoice."""
    lines = text.splitlines()
    return Invoice(
        file=file,
        sha256=sha256,
        has_text=bool(text.strip()),
        credit_note=bool(re.search(r"\bkreditnota\b", text, re.I)),
        number=_find_number(text),
        date=_find_date(lines),
        cvr=tuple(dict.fromkeys(m[1].replace(" ", "") for m in _CVR.finditer(text))),
        subtotal=_find_amount(lines, _SUBTOTAL),
        vat=_find_amount(lines, _VAT, _NOT_VAT),
        total=_find_total(lines),
        accounts=_find_accounts(text),
    )


def read_pdf(path: Path) -> Invoice:
    """Read a PDF. A file that cannot be opened gets ``has_text=False``."""
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    try:
        pages = PdfReader(path).pages
        text = "\n".join(p.extract_text(extraction_mode="layout") for p in pages)
    except Exception:  # pypdf fails in many ways on damaged or locked files
        text = ""
    return parse_text(text, str(path), sha)
