"""Command line: ``invoice-check check`` and ``invoice-check approve``."""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

from . import __version__, history
from .checks import Finding, check
from .parser import read_pdf


def _find_pdfs(paths: list[Path]) -> list[Path]:
    files: set[Path] = set()
    for path in paths:
        if path.is_dir():
            files |= {p.resolve() for p in path.rglob("*")
                      if p.is_file() and p.suffix.lower() == ".pdf"}
        elif path.is_file():
            files.add(path.resolve())
        else:
            raise FileNotFoundError(f"Not found: {path}")
    if not files:
        raise FileNotFoundError("No PDF files found")
    return sorted(files)


def _cvr(text: str) -> str:
    digits = re.sub(r"^DK|[ \-]", "", text.upper())
    if not re.fullmatch(r"\d{8}", digits):
        raise argparse.ArgumentTypeError("a CVR number has 8 digits")
    return digits


def _safe_cell(text: str) -> str:
    """Stop Excel from running a file name as a formula."""
    return "'" + text if text.startswith(("=", "+", "-", "@")) else text


def _write_csv(path: Path, findings: list[Finding]) -> None:
    # Semicolons and a BOM, so Excel with Danish settings opens it correctly.
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        out = csv.writer(file, delimiter=";")
        out.writerow(["Level", "File", "Code", "Message"])
        for f in findings:
            out.writerow([f.level, _safe_cell(Path(f.file).name), f.code, f.message])


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="invoice-check", description="Check Danish PDF invoices before you pay them.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (("check", "find invoices that need a closer look"),
                       ("approve", "remember invoices you have verified yourself")):
        sub = commands.add_parser(name, help=text)
        sub.add_argument("paths", nargs="+", type=Path, help="PDF files or folders")
        sub.add_argument("--history", type=Path, default=Path("invoice-history.json"),
                         help="history file (default: %(default)s)")
        if name == "check":
            sub.add_argument("--own-cvr", type=_cvr, help="your own CVR number")
            sub.add_argument("--csv", type=Path, help="also save the findings as CSV")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Return 0 when nothing was found, 1 for findings and 2 for errors."""
    args = _parser().parse_args(argv)
    try:
        files = _find_pdfs(args.paths)
        known = history.load(args.history)
        invoices = [read_pdf(p) for p in files]

        if args.command == "approve":
            before = {(i.file, i.sha256) for i in known}
            new = [i for i in invoices if (i.file, i.sha256) not in before]
            history.save(args.history, known + new)
            print(f"Invoices approved: {len(new)}")
            return 0

        findings = check(invoices, known, args.own_cvr)
        if args.csv:
            _write_csv(args.csv, findings)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    for f in findings:
        print(f"[{f.level}] {Path(f.file).name}: {f.message}")
    print(f"\nInvoices read: {len(invoices)}. Findings: {len(findings)}.")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
