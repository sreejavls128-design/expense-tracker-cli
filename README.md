# Expense Tracker

A command-line expense tracker written in Python.

Project URL: https://roadmap.sh/projects/expense-tracker

## Features
- Add, update, delete and list expenses
- Total and monthly summaries
- Categories, monthly budgets and CSV export

## Usage
Requires Python 3.8+.

```bash
python3 expense.py add --description "Lunch" --amount 20
python3 expense.py update --id 1 --amount 25
python3 expense.py list
python3 expense.py summary --month 12
python3 expense.py budget --month 12 --amount 500
python3 expense.py export --output expenses.csv
python3 expense.py delete --id 1
```

Data is stored in `~/.expenses.json`.
