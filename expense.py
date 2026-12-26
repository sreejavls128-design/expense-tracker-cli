#!/usr/bin/env python3
"""Expense Tracker CLI (Python 3.8+, standard library only)."""
import argparse
import calendar
import csv
import json
import os
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

DATA_FILE = Path(os.environ.get("EXPENSE_FILE", Path.home() / ".expenses.json"))


class ExpenseError(Exception):
    """A problem that should be shown to the user without a traceback."""


# ---------- Storage ----------
def load_data():
    if not DATA_FILE.exists():
        return {"next_id": 1, "expenses": [], "budgets": {}}
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ExpenseError(f"Could not read {DATA_FILE}: {exc}")


def save_data(data):
    # Write to a temp file, then swap it in, so a crash cannot corrupt the data.
    tmp = DATA_FILE.with_name(DATA_FILE.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, DATA_FILE)


# ---------- Input validation ----------
def amount_type(text):
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"'{text}' is not a number")
    if not value.is_finite() or value <= 0:
        raise argparse.ArgumentTypeError("amount must be greater than 0")
    if value.as_tuple().exponent < -2:
        raise argparse.ArgumentTypeError("use at most 2 decimal places")
    return value


def text_type(text):
    if not text.strip():
        raise argparse.ArgumentTypeError("cannot be empty")
    return text.strip()


def date_type(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d").date().isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError("date must be YYYY-MM-DD")


# ---------- Helpers ----------
def money(value):
    value = Decimal(value)
    return f"${value:.0f}" if value == value.to_integral_value() else f"${value:.2f}"


def total(expenses):
    return sum((Decimal(e["amount"]) for e in expenses), Decimal(0))


def find(data, expense_id):
    for expense in data["expenses"]:
        if expense["id"] == expense_id:
            return expense
    raise ExpenseError(f"No expense with ID {expense_id}")


def select(data, month=None, category=None):
    result = data["expenses"]
    if month:
        prefix = f"{date.today().year}-{month:02d}"
        result = [e for e in result if e["date"].startswith(prefix)]
    if category:
        result = [e for e in result if e["category"].lower() == category.lower()]
    return result


def warn_if_over_budget(data, month_key):
    budget = data["budgets"].get(month_key)
    if budget is None:
        return
    spent = total([e for e in data["expenses"] if e["date"].startswith(month_key)])
    if spent > Decimal(budget):
        print(f"Warning: budget for {month_key} exceeded by "
              f"{money(spent - Decimal(budget))} ({money(spent)} of {money(budget)})")


# ---------- Commands ----------
def cmd_add(args, data):
    expense = {
        "id": data["next_id"],
        "date": args.date or date.today().isoformat(),
        "description": args.description,
        "amount": str(args.amount),
        "category": args.category or "General",
    }
    data["expenses"].append(expense)
    data["next_id"] += 1  # IDs are never reused after deletion
    save_data(data)
    print(f"Expense added successfully (ID: {expense['id']})")
    warn_if_over_budget(data, expense["date"][:7])


def cmd_update(args, data):
    changes = {key: getattr(args, key)
               for key in ("description", "amount", "category", "date")
               if getattr(args, key) is not None}
    if not changes:
        raise ExpenseError("Nothing to update: give at least one field")
    if "amount" in changes:
        changes["amount"] = str(changes["amount"])
    expense = find(data, args.id)
    expense.update(changes)
    save_data(data)
    print("Expense updated successfully")
    warn_if_over_budget(data, expense["date"][:7])


def cmd_delete(args, data):
    data["expenses"].remove(find(data, args.id))
    save_data(data)
    print("Expense deleted successfully")


def cmd_list(args, data):
    expenses = select(data, category=args.category)
    if not expenses:
        print("No expenses found")
        return
    print(f"{'ID':<4}{'Date':<12}{'Category':<12}{'Amount':>10}  Description")
    for e in expenses:
        print(f"{e['id']:<4}{e['date']:<12}{e['category']:<12}"
              f"{money(e['amount']):>10}  {e['description']}")


def cmd_summary(args, data):
    expenses = select(data, args.month, args.category)
    label = "Total expenses"
    if args.month:
        label += f" for {calendar.month_name[args.month]}"
    if args.category:
        label += f" in {args.category}"
    print(f"{label}: {money(total(expenses))}")


def cmd_budget(args, data):
    month_key = f"{date.today().year}-{args.month:02d}"
    data["budgets"][month_key] = str(args.amount)
    save_data(data)
    print(f"Budget for {calendar.month_name[args.month]} set to {money(args.amount)}")
    warn_if_over_budget(data, month_key)


def cmd_export(args, data):
    fields = ["id", "date", "description", "amount", "category"]
    try:
        with open(args.output, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(data["expenses"])
    except OSError as exc:
        raise ExpenseError(f"Could not export: {exc}")
    print(f"Exported {len(data['expenses'])} expenses to {args.output}")


# ---------- CLI ----------
def build_parser():
    parser = argparse.ArgumentParser(prog="expense-tracker",
                                     description="Track your expenses.")
    sub = parser.add_subparsers(dest="command", required=True)
    month = {"type": int, "choices": range(1, 13), "metavar": "1-12"}

    def command(name, func, help_text):
        p = sub.add_parser(name, help=help_text)
        p.set_defaults(func=func)
        return p

    p = command("add", cmd_add, "add an expense")
    p.add_argument("--description", required=True, type=text_type)
    p.add_argument("--amount", required=True, type=amount_type)
    p.add_argument("--category", type=text_type)
    p.add_argument("--date", type=date_type, help="YYYY-MM-DD (default: today)")

    p = command("update", cmd_update, "update an expense")
    p.add_argument("--id", required=True, type=int)
    p.add_argument("--description", type=text_type)
    p.add_argument("--amount", type=amount_type)
    p.add_argument("--category", type=text_type)
    p.add_argument("--date", type=date_type)

    p = command("delete", cmd_delete, "delete an expense")
    p.add_argument("--id", required=True, type=int)

    p = command("list", cmd_list, "show expenses")
    p.add_argument("--category", type=text_type)

    p = command("summary", cmd_summary, "show totals")
    p.add_argument("--month", **month)
    p.add_argument("--category", type=text_type)

    p = command("budget", cmd_budget, "set a monthly budget (current year)")
    p.add_argument("--month", required=True, **month)
    p.add_argument("--amount", required=True, type=amount_type)

    p = command("export", cmd_export, "export all expenses to CSV")
    p.add_argument("--output", default="expenses.csv")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        args.func(args, load_data())
    except (ExpenseError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())