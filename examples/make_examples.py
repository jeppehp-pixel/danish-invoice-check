"""Create fictional test invoices: python examples/make_examples.py [folder]"""

import sys
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def make(path, name, cvr, number, date, subtotal, vat, total, account):
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(50, 780, name)
    c.setFont("Helvetica", 11)
    c.drawString(50, 760, "OPDIGTET TESTFAKTURA / FICTIONAL TEST INVOICE")
    if cvr:
        c.drawString(50, 740, f"CVR-nr. {cvr}")
    c.drawString(50, 700, "Kunde: Testkunden ApS, CVR: 11111111")
    c.drawString(350, 740, f"Fakturanr.: {number}")
    c.drawString(350, 722, f"Fakturadato: {date}")
    c.drawString(350, 704, "Forfaldsdato: 31-12-2026")
    c.drawString(50, 640, "Vare")
    c.drawRightString(545, 640, subtotal)
    for y, label, amount in ((580, "Subtotal", subtotal), (562, "Moms (25,00 %)", vat),
                             (544, "Total DKK", total)):
        c.drawString(350, y, label)
        c.drawRightString(545, y, amount)
    c.drawString(50, 480, account)
    c.save()


def main(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    a = ("Nordlys Kontor (test)", "22222222")
    b = ("Havnens VVS (test)", "33333333")
    account_a = "Reg.nr. 1234  Kontonr. 0001234567"
    make(folder / "01-ok.pdf", *a, "1001", "01-10-2026",
         "1.000,00", "250,00", "1.250,00", account_a)
    make(folder / "02-same-number.pdf", *a, "1001", "20-10-2026",
         "1.000,00", "250,00", "1.250,00", account_a)
    make(folder / "03-new-account.pdf", *a, "1002", "01-11-2026",
         "2.400,00", "600,00", "3.000,00", "Reg.nr. 9999  Kontonr. 7654321000")
    make(folder / "04-wrong-sum.pdf", *b, "A-77", "5. november 2026",
         "800,00", "200,00", "1.100,00", "IBAN: DK00 5555 0009 8765 43")
    make(folder / "05-no-cvr.pdf", "Ukendt Firma (test)", None, "9", "06-11-2026",
         "400,00", "100,00", "500,00", "Reg.nr. 4321  Kontonr. 1112223334")
    c = canvas.Canvas(str(folder / "06-no-text.pdf"), pagesize=A4)
    c.rect(50, 500, 400, 200)
    c.save()


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "invoices")
