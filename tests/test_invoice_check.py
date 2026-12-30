import importlib.util
from decimal import Decimal
from pathlib import Path

import pytest

from danish_invoice_check import check, parse_text, read_pdf
from danish_invoice_check.cli import main

OWN_CVR = "11111111"
TEXT = """Firma A/S   CVR-nr. DK 22 22 22 22
Fakturanr.: {number}      Fakturadato: {date}
Subtotal 1.000,00
Moms 25,00 % 250,00
At betale 1.250,00
Reg.nr. {account}
"""


def make(file, number="1", date="01-10-2026", account="1234 Kontonr. 1234567"):
    return parse_text(TEXT.format(number=number, date=date, account=account), file, file)


def codes(findings, file):
    return {f.code for f in findings if f.file == file}


@pytest.fixture
def folder(tmp_path):
    path = Path(__file__).parent.parent / "examples" / "make_examples.py"
    spec = importlib.util.spec_from_file_location("make_examples", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.main(tmp_path / "pdf")
    return tmp_path / "pdf"


def test_reads_fields():
    inv = make("a", number="F-12")
    assert (inv.number, inv.cvr, inv.accounts) == ("F-12", ("22222222",), {"1234-0001234567"})
    assert (inv.subtotal, inv.vat, inv.total) == (Decimal(1000), Decimal(250), Decimal(1250))


@pytest.mark.parametrize("date", ["2026-10-01", "1.10.2026", "01/10/2026", "1. oktober 2026"])
def test_date_formats(date):
    assert make("a", date=date).date.isoformat() == "2026-10-01"


def test_due_date_is_not_invoice_date():
    assert parse_text("Forfaldsdato: 01-10-2026").date is None


def test_totals_with_and_without_vat():
    inv = parse_text("Total ekskl. moms 80,00\nMoms 20,00\nTotal inkl. moms 100,00")
    assert (inv.subtotal, inv.vat, inv.total) == (Decimal(80), Decimal(20), Decimal(100))


def test_danish_iban_equals_domestic_account():
    assert parse_text("IBAN: DK50 1234 0001 2345 67").accounts == make("b").accounts


def test_fi_creditor_number():
    assert parse_text("+71<123456789012345+87654321<").accounts == {"FI-87654321"}


def test_vat_other_than_25_percent():
    inv = parse_text("Subtotal 100,00\nMoms 10,00\nAt betale 110,00", "a", "a")
    assert "vat-not-25" in codes(check([inv]), "a")


def test_monthly_subscription_is_not_a_duplicate():
    findings = check([make("a"), make("b", number="2", date="01-11-2026")])
    assert codes(findings, "b") == set()


def test_same_amount_a_few_days_later():
    findings = check([make("a"), make("b", number="2", date="03-10-2026")])
    assert codes(findings, "b") == {"same-amount"}


def test_changed_account_against_history():
    new = make("b", number="2", date="01-11-2026", account="9999 Kontonr. 7654321")
    assert codes(check([new], [make("a")]), "b") == {"changed-account"}


def test_examples(folder):
    found = {}
    for f in check([read_pdf(p) for p in sorted(folder.glob("*.pdf"))], own_cvr=OWN_CVR):
        found.setdefault(Path(f.file).name[:2], set()).add(f.code)
    assert found == {
        "01": {"first-account"},
        "02": {"same-number"},
        "03": {"changed-account"},
        "04": {"sum-mismatch", "first-account"},
        "05": {"missing-cvr"},
        "06": {"unreadable"},
    }


def test_approve_and_csv(folder, tmp_path):
    hist = ["--history", str(tmp_path / "h.json")]
    ok = str(folder / "01-ok.pdf")
    assert main(["check", ok, "--own-cvr", OWN_CVR, *hist]) == 1
    assert main(["approve", ok, *hist]) == 0
    assert main(["check", ok, "--own-cvr", OWN_CVR, *hist]) == 0
    copy = tmp_path / "=copy.pdf"
    copy.write_bytes(Path(ok).read_bytes())
    out = tmp_path / "out.csv"
    assert main(["check", str(copy), "--own-cvr", OWN_CVR, "--csv", str(out), *hist]) == 1
    assert "HIGH;'=copy.pdf;same-file" in out.read_text(encoding="utf-8-sig")
    assert main(["check", str(tmp_path / "missing"), *hist]) == 2
