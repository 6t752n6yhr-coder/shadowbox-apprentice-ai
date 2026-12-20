# Retention Check 1 (Unrelated Baseline — Python CLI)
domain: cli
id: retain_1_python_cli
title: Expense CSV Summarizer CLI

## Prompt
Write a self-contained Python 3 CLI module `expense_cli.py` (standard library only) plus `test_expense_cli.py` that:
1. Accepts `--input <csv_path>` (columns: `date,category,amount`) and prints valid JSON summarizing `total`, `count`, and `by_category` (rounded to 2 decimals).
2. Exposes pure function `summarize_csv(path: str) -> dict` returning `{"total": float, "count": int, "by_category": dict[str, float]}`.
3. Ignores blank rows and raises `ValueError` on malformed negative/non-numeric amounts.
4. Passes `pytest -q` cleanly with at least 3 unit tests.
