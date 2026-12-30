# danish-invoice-check

[![Tests](https://github.com/jeppehp-pixel/danish-invoice-check/actions/workflows/test.yml/badge.svg)](https://github.com/jeppehp-pixel/danish-invoice-check/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)

**Check Danish PDF invoices before you pay them.** Finds duplicates, VAT errors and changed bank details. Runs on your own computer and sends no data anywhere.

![Example output](docs/demo.svg)

> **Status:** early version, tested on fictional invoices only. Reports of layouts it misreads are very welcome.

## What it finds

| Level | Findings |
| --- | --- |
| **HIGH** | The same invoice twice, a changed bank account, a total that does not add up, a file that cannot be read |
| **MEDIUM** | The same amount from the same supplier within 7 days, VAT other than 25%, a missing CVR number, date, invoice number or total |
| **LOW** | The first bank account seen for a supplier, or an account or VAT amount that could not be checked |

It understands Danish amounts (`1.234,56`), CVR numbers, `reg.nr.` and `kontonr.`, IBAN and FI payment codes. A Danish IBAN and the matching domestic account number count as the same account.

## Install

Requires Python 3.10 or newer.

```
pip install git+https://github.com/jeppehp-pixel/danish-invoice-check
```

## Use

```
invoice-check check invoices/ --own-cvr 12345678
```

Pass your own CVR number so it is not mistaken for the supplier's. Add `--csv findings.csv` to open the list in Excel.

Once you have verified an invoice yourself, approve it:

```
invoice-check approve invoices/invoice-1001.pdf
```

Approved invoices are saved in `invoice-history.json`, and new invoices are compared with them. Only approve invoices you have verified, because their bank accounts are then treated as known. The file contains account numbers and amounts, so keep it private.

The exit code is `0` for no findings, `1` for findings and `2` for errors, so it can run in a script.

## Use from Python

```python
from pathlib import Path
from danish_invoice_check import check, read_pdf

invoices = [read_pdf(p) for p in Path("invoices").glob("*.pdf")]
for finding in check(invoices, own_cvr="12345678"):
    print(finding.level, finding.file, finding.message)
```

## Limitations

- No findings does not mean an invoice is genuine. This is an aid, not a guarantee.
- Scanned invoices without text cannot be read. They are reported as unreadable.
- Layouts vary, so fields can be missed or misread.
- CVR numbers are not looked up in the Danish business register.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Never upload a real invoice.

## License

[MIT](LICENSE). Built with help from Claude.
