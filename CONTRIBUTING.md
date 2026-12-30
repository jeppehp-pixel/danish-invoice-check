# Contributing

The most useful contribution is an invoice layout that is misread.

**Never upload a real invoice.** Recreate the relevant lines with fictional names, numbers and amounts.

## Set up

```
git clone https://github.com/jeppehp-pixel/danish-invoice-check
cd danish-invoice-check
pip install -e ".[dev]"
pytest
ruff check .
```

Create sample PDFs with `python examples/make_examples.py`.

## Pull requests

- Add a test that fails without your change.
- Keep the parser strict: a field it is unsure about should be missing, not guessed.
- Keep it offline: no network calls.
