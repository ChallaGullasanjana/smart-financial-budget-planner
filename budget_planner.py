"""Smart Financial Literacy and Budget Planner for Public.

Core validation, SQLite persistence, monthly budget summary calculations,
savings goals, user accounts, and CSV export.
"""

from __future__ import annotations

import csv
import io
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from werkzeug.security import check_password_hash, generate_password_hash

DEFAULT_CATEGORIES: Tuple[str, ...] = (
    "Food",
    "Housing",
    "Utilities",
    "Transport",
    "Healthcare",
    "Education",
    "Personal",
    "Miscellaneous",
)


class BudgetValidationError(ValueError):
    """Raised when invalid or incomplete financial data is submitted."""


def validate_non_empty(text: str, field_name: str) -> str:
    cleaned = (text or "").strip()
    if not cleaned:
        raise BudgetValidationError(f"{field_name} cannot be empty.")
    return cleaned


def validate_positive_amount(raw_value: str | float, field: str = "Amount") -> float:
    try:
        amount = float(raw_value)
    except (TypeError, ValueError) as exc:
        raise BudgetValidationError(f"{field} must be a valid numeric value.") from exc
    if amount <= 0:
        raise BudgetValidationError(f"{field} must be greater than zero.")
    return round(amount, 2)


def validate_non_negative_amount(raw_value: str | float, field: str = "Amount") -> float:
    if raw_value in ("", None):
        return 0.0
    try:
        amount = float(raw_value)
    except (TypeError, ValueError) as exc:
        raise BudgetValidationError(f"{field} must be a valid numeric value.") from exc
    if amount < 0:
        raise BudgetValidationError(f"{field} cannot be negative.")
    return round(amount, 2)


def validate_month(month_str: str) -> str:
    cleaned = (month_str or "").strip()
    try:
        datetime.strptime(cleaned, "%Y-%m")
    except ValueError as exc:
        raise BudgetValidationError("Month must follow YYYY-MM format.") from exc
    return cleaned


def validate_date(date_str: str) -> str:
    cleaned = (date_str or "").strip()
    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
    except ValueError as exc:
        raise BudgetValidationError("Date must follow YYYY-MM-DD format.") from exc
    return cleaned


class BudgetDatabase:
    """SQLite persistence layer for users, incomes, expenses, budgets, and goals."""

    def __init__(self, db_path: str | Path = "budget_planner.db") -> None:
        self.db_path = Path(db_path)
        self.conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._create_tables()

    def _create_tables(self) -> None:
        with self.conn:
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    full_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS incomes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL DEFAULT 1,
                    source TEXT NOT NULL,
                    amount REAL NOT NULL CHECK(amount > 0),
                    entry_date TEXT NOT NULL,
                    month TEXT NOT NULL
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS expenses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL DEFAULT 1,
                    category TEXT NOT NULL,
                    description TEXT NOT NULL,
                    amount REAL NOT NULL CHECK(amount > 0),
                    entry_date TEXT NOT NULL,
                    month TEXT NOT NULL
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS budgets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL DEFAULT 1,
                    month TEXT NOT NULL,
                    category TEXT NOT NULL,
                    limit_amount REAL NOT NULL CHECK(limit_amount > 0),
                    UNIQUE(user_id, month, category)
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS savings_goals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL DEFAULT 1,
                    title TEXT NOT NULL,
                    target_amount REAL NOT NULL CHECK(target_amount > 0),
                    saved_amount REAL NOT NULL DEFAULT 0 CHECK(saved_amount >= 0),
                    target_date TEXT
                )
                """
            )

    def close(self) -> None:
        self.conn.close()


class BudgetPlannerService:
    """Implements Income, Expense, Budget, Calculation, Savings Goals, and Summary modules."""

    def __init__(self, db: BudgetDatabase, user_id: int = 1) -> None:
        self.db = db
        self.user_id = user_id

    # --- User Account Helpers ---

    def register_user(self, username: str, full_name: str, password: str) -> int:
        uname = validate_non_empty(username, "Username").lower()
        if len(uname) < 3 or " " in uname:
            raise BudgetValidationError("Username must be at least 3 characters with no spaces.")
        name = validate_non_empty(full_name, "Full name")
        pwd = validate_non_empty(password, "Password")
        if len(pwd) < 4:
            raise BudgetValidationError("Password must be at least 4 characters.")

        existing = self.db.conn.execute(
            "SELECT id FROM users WHERE username = ?", (uname,)
        ).fetchone()
        if existing:
            raise BudgetValidationError("This username is already registered.")

        pwd_hash = generate_password_hash(pwd)
        now_iso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.db.conn:
            cur = self.db.conn.execute(
                "INSERT INTO users (username, full_name, password_hash, created_at) VALUES (?,?,?,?)",
                (uname, name, pwd_hash, now_iso),
            )
        return int(cur.lastrowid)

    def authenticate_user(self, username: str, password: str) -> Dict[str, Any]:
        uname = validate_non_empty(username, "Username").lower()
        pwd = validate_non_empty(password, "Password")
        row = self.db.conn.execute(
            "SELECT id, username, full_name, password_hash FROM users WHERE username = ?",
            (uname,),
        ).fetchone()
        if not row or not check_password_hash(row["password_hash"], pwd):
            raise BudgetValidationError("Invalid username or password.")
        return {
            "id": int(row["id"]),
            "username": row["username"],
            "full_name": row["full_name"],
        }

    def get_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        row = self.db.conn.execute(
            "SELECT id, username, full_name FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if not row:
            return None
        return {
            "id": int(row["id"]),
            "username": row["username"],
            "full_name": row["full_name"],
        }

    # --- Income & Expense Methods ---

    def add_income(self, source: str, raw_amt: str | float, entry_date: str) -> int:
        src = validate_non_empty(source, "Income source")
        amt = validate_positive_amount(raw_amt, "Income amount")
        dt = validate_date(entry_date)
        with self.db.conn:
            cur = self.db.conn.execute(
                "INSERT INTO incomes (user_id, source, amount, entry_date, month) VALUES (?,?,?,?,?)",
                (self.user_id, src, amt, dt, dt[:7]),
            )
        return int(cur.lastrowid)

    def delete_income(self, income_id: int) -> bool:
        with self.db.conn:
            cur = self.db.conn.execute(
                "DELETE FROM incomes WHERE id = ? AND user_id = ?",
                (income_id, self.user_id),
            )
        return cur.rowcount > 0

    def list_incomes(self, month: Optional[str] = None) -> List[Dict[str, Any]]:
        if month:
            mon = validate_month(month)
            rows = self.db.conn.execute(
                "SELECT id, source, amount, entry_date, month FROM incomes "
                "WHERE user_id = ? AND month = ? ORDER BY entry_date DESC, id DESC",
                (self.user_id, mon),
            ).fetchall()
        else:
            rows = self.db.conn.execute(
                "SELECT id, source, amount, entry_date, month FROM incomes "
                "WHERE user_id = ? ORDER BY entry_date DESC, id DESC",
                (self.user_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def add_expense(
        self, category: str, desc: str, raw_amt: str | float, entry_date: str
    ) -> int:
        cat = validate_non_empty(category, "Expense category")
        if cat not in DEFAULT_CATEGORIES:
            raise BudgetValidationError(f"Unsupported category '{cat}'.")
        clean_desc = validate_non_empty(desc, "Expense description")
        amt = validate_positive_amount(raw_amt, "Expense amount")
        dt = validate_date(entry_date)
        with self.db.conn:
            cur = self.db.conn.execute(
                "INSERT INTO expenses (user_id, category, description, amount, entry_date, month) "
                "VALUES (?,?,?,?,?,?)",
                (self.user_id, cat, clean_desc, amt, dt, dt[:7]),
            )
        return int(cur.lastrowid)

    def delete_expense(self, expense_id: int) -> bool:
        with self.db.conn:
            cur = self.db.conn.execute(
                "DELETE FROM expenses WHERE id = ? AND user_id = ?",
                (expense_id, self.user_id),
            )
        return cur.rowcount > 0

    def list_expenses(self, month: Optional[str] = None) -> List[Dict[str, Any]]:
        if month:
            mon = validate_month(month)
            rows = self.db.conn.execute(
                "SELECT id, category, description, amount, entry_date, month FROM expenses "
                "WHERE user_id = ? AND month = ? ORDER BY entry_date DESC, id DESC",
                (self.user_id, mon),
            ).fetchall()
        else:
            rows = self.db.conn.execute(
                "SELECT id, category, description, amount, entry_date, month FROM expenses "
                "WHERE user_id = ? ORDER BY entry_date DESC, id DESC",
                (self.user_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    # --- Budget Limits ---

    def set_category_budget(
        self, month: str, category: str, raw_limit: str | float
    ) -> None:
        mon = validate_month(month)
        cat = validate_non_empty(category, "Budget category")
        if cat not in DEFAULT_CATEGORIES:
            raise BudgetValidationError(f"Unsupported category '{cat}'.")
        lim = validate_positive_amount(raw_limit, "Budget limit")
        with self.db.conn:
            self.db.conn.execute(
                "INSERT INTO budgets (user_id, month, category, limit_amount) VALUES (?,?,?,?) "
                "ON CONFLICT(user_id, month, category) DO UPDATE SET limit_amount = excluded.limit_amount",
                (self.user_id, mon, cat, lim),
            )

    def get_budget_map(self, month: str) -> Dict[str, float]:
        mon = validate_month(month)
        rows = self.db.conn.execute(
            "SELECT category, limit_amount FROM budgets WHERE user_id = ? AND month = ?",
            (self.user_id, mon),
        ).fetchall()
        return {r["category"]: float(r["limit_amount"]) for r in rows}

    def list_available_months(self) -> List[str]:
        rows = self.db.conn.execute(
            """
            SELECT month FROM incomes WHERE user_id = ?
            UNION
            SELECT month FROM expenses WHERE user_id = ?
            UNION
            SELECT month FROM budgets WHERE user_id = ?
            ORDER BY month DESC
            """,
            (self.user_id, self.user_id, self.user_id),
        ).fetchall()
        months = [r["month"] for r in rows]
        if not months:
            months.append(datetime.now().strftime("%Y-%m"))
        return months

    # --- Savings Goals ---

    def add_savings_goal(
        self, title: str, raw_target: str | float, raw_saved: str | float = 0.0, target_date: str = ""
    ) -> int:
        clean_title = validate_non_empty(title, "Goal title")
        target = validate_positive_amount(raw_target, "Target amount")
        saved = validate_non_negative_amount(raw_saved, "Initial saved amount")
        clean_date = ""
        if (target_date or "").strip():
            clean_date = validate_date(target_date)
        with self.db.conn:
            cur = self.db.conn.execute(
                "INSERT INTO savings_goals (user_id, title, target_amount, saved_amount, target_date) "
                "VALUES (?,?,?,?,?)",
                (self.user_id, clean_title, target, saved, clean_date),
            )
        return int(cur.lastrowid)

    def add_goal_contribution(self, goal_id: int, raw_amount: str | float) -> None:
        amt = validate_positive_amount(raw_amount, "Contribution amount")
        with self.db.conn:
            self.db.conn.execute(
                "UPDATE savings_goals SET saved_amount = ROUND(saved_amount + ?, 2) "
                "WHERE id = ? AND user_id = ?",
                (amt, goal_id, self.user_id),
            )

    def delete_savings_goal(self, goal_id: int) -> bool:
        with self.db.conn:
            cur = self.db.conn.execute(
                "DELETE FROM savings_goals WHERE id = ? AND user_id = ?",
                (goal_id, self.user_id),
            )
        return cur.rowcount > 0

    def list_savings_goals(self) -> List[Dict[str, Any]]:
        rows = self.db.conn.execute(
            "SELECT id, title, target_amount, saved_amount, target_date FROM savings_goals "
            "WHERE user_id = ? ORDER BY id DESC",
            (self.user_id,),
        ).fetchall()
        goals = []
        for r in rows:
            target = float(r["target_amount"])
            saved = float(r["saved_amount"])
            pct = round(min((saved / target) * 100.0, 100.0), 1) if target > 0 else 0.0
            goals.append(
                {
                    "id": int(r["id"]),
                    "title": r["title"],
                    "target_amount": round(target, 2),
                    "saved_amount": round(saved, 2),
                    "target_date": r["target_date"] or "",
                    "progress_pct": pct,
                    "completed": saved >= target,
                }
            )
        return goals

    # --- Calculations, Alerts & Exports ---

    def calculate_monthly_summary(self, month: str) -> Dict[str, Any]:
        mon = validate_month(month)
        cur = self.db.conn.cursor()
        tot_inc = cur.execute(
            "SELECT COALESCE(SUM(amount), 0.0) FROM incomes WHERE user_id = ? AND month = ?",
            (self.user_id, mon),
        ).fetchone()[0]
        tot_exp = cur.execute(
            "SELECT COALESCE(SUM(amount), 0.0) FROM expenses WHERE user_id = ? AND month = ?",
            (self.user_id, mon),
        ).fetchone()[0]
        balance = round(tot_inc - tot_exp, 2)
        sav_rate = round((balance / tot_inc) * 100.0, 2) if tot_inc > 0 else 0.0

        exp_rows = cur.execute(
            "SELECT category, COALESCE(SUM(amount), 0.0) AS spent FROM expenses "
            "WHERE user_id = ? AND month = ? GROUP BY category",
            (self.user_id, mon),
        ).fetchall()
        spent_map = {r["category"]: float(r["spent"]) for r in exp_rows}
        budget_map = self.get_budget_map(mon)

        breakdown: List[Dict[str, Any]] = []
        alerts: List[Dict[str, Any]] = []
        tot_planned = 0.0

        for cat in DEFAULT_CATEGORIES:
            spent = round(spent_map.get(cat, 0.0), 2)
            planned = round(budget_map.get(cat, 0.0), 2)
            if spent == 0.0 and planned == 0.0:
                continue
            tot_planned += planned
            variance = round(planned - spent, 2) if planned > 0 else 0.0
            utilization = round((spent / planned) * 100.0, 1) if planned > 0 else 0.0

            if planned > 0 and spent > planned:
                status = "OVER BUDGET"
                alerts.append({"category": cat, "status": status, "message": f"{cat} exceeded limit by Rs. {abs(variance):.2f}"})
            elif planned > 0 and spent == planned:
                status = "AT LIMIT"
                alerts.append({"category": cat, "status": status, "message": f"{cat} reached 100% of monthly limit"})
            elif planned > 0 and spent >= 0.85 * planned:
                status = "NEAR LIMIT"
                alerts.append({"category": cat, "status": status, "message": f"{cat} at {utilization:.1f}% of planned limit"})
            else:
                status = "WITHIN BUDGET" if planned > 0 else "NO LIMIT SET"

            breakdown.append(
                {
                    "category": cat,
                    "planned": planned,
                    "spent": spent,
                    "variance": variance,
                    "utilization_pct": utilization,
                    "status": status,
                }
            )

        return {
            "month": mon,
            "total_income": round(float(tot_inc), 2),
            "total_expenses": round(float(tot_exp), 2),
            "total_planned_budget": round(tot_planned, 2),
            "remaining_balance": balance,
            "savings_rate_pct": sav_rate,
            "categories": breakdown,
            "alerts": alerts,
        }

    def format_summary_report(self, month: str) -> str:
        s = self.calculate_monthly_summary(month)
        sep, dash = "=" * 72, "-" * 72
        lines = [
            sep,
            f"      SMART FINANCIAL BUDGET PLANNER - MONTHLY SUMMARY ({s['month']})",
            sep,
            f"Total Monthly Income      : Rs. {s['total_income']:10.2f}",
            f"Total Planned Budget      : Rs. {s['total_planned_budget']:10.2f}",
            f"Total Actual Expenses     : Rs. {s['total_expenses']:10.2f}",
            f"Remaining Balance         : Rs. {s['remaining_balance']:10.2f}",
            f"Savings Rate              : {s['savings_rate_pct']:10.2f} %",
            dash,
            f"{'Category':<15} {'Planned(Rs.)':>12} {'Spent(Rs.)':>12} "
            f"{'Variance':>12} {'Status':<15}",
            dash,
        ]
        for r in s["categories"]:
            lines.append(
                f"{r['category']:<15} {r['planned']:>12.2f} {r['spent']:>12.2f} "
                f"{r['variance']:>12.2f} {r['status']:<15}"
            )
        lines.append(sep)
        return "\n".join(lines)

    def render_summary_csv_text(self, month: str) -> str:
        s = self.calculate_monthly_summary(month)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Month", "Category", "Planned", "Spent", "Variance", "Status"])
        for r in s["categories"]:
            writer.writerow(
                [
                    s["month"],
                    r["category"],
                    f"{r['planned']:.2f}",
                    f"{r['spent']:.2f}",
                    f"{r['variance']:.2f}",
                    r["status"],
                ]
            )
        return buf.getvalue()

    def export_summary_csv(self, month: str, output_path: str | Path) -> Path:
        dest = Path(output_path)
        dest.write_text(self.render_summary_csv_text(month), encoding="utf-8")
        return dest


def ensure_demo_account_and_seed(db: BudgetDatabase, force_reset: bool = False) -> int:
    """Create the public demo user and populate the October 2026 sample ledger."""
    row = db.conn.execute(
        "SELECT id FROM users WHERE username = 'demo'"
    ).fetchone()
    if row:
        demo_id = int(row["id"])
    else:
        pwd_hash = generate_password_hash("demo123")
        now_iso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with db.conn:
            cur = db.conn.execute(
                "INSERT INTO users (username, full_name, password_hash, created_at) VALUES (?,?,?,?)",
                ("demo", "Public Demo Household", pwd_hash, now_iso),
            )
        demo_id = int(cur.lastrowid)

    has_records = (
        db.conn.execute(
            "SELECT COUNT(*) FROM incomes WHERE user_id = ?", (demo_id,)
        ).fetchone()[0]
        > 0
        or db.conn.execute(
            "SELECT COUNT(*) FROM expenses WHERE user_id = ?", (demo_id,)
        ).fetchone()[0]
        > 0
    )

    if has_records and not force_reset:
        return demo_id

    with db.conn:
        db.conn.execute("DELETE FROM incomes WHERE user_id = ?", (demo_id,))
        db.conn.execute("DELETE FROM expenses WHERE user_id = ?", (demo_id,))
        db.conn.execute("DELETE FROM budgets WHERE user_id = ?", (demo_id,))
        db.conn.execute("DELETE FROM savings_goals WHERE user_id = ?", (demo_id,))

    svc = BudgetPlannerService(db, user_id=demo_id)
    svc.add_income("Monthly Salary", 45000.00, "2026-10-01")
    svc.add_income("Freelance / Part-Time", 7500.00, "2026-10-12")

    limits = {
        "Housing": 14000.00,
        "Food": 8500.00,
        "Utilities": 3500.00,
        "Transport": 3000.00,
        "Healthcare": 2500.00,
        "Education": 4000.00,
        "Personal": 3000.00,
        "Miscellaneous": 2000.00,
    }
    for cat, lim in limits.items():
        svc.set_category_budget("2026-10", cat, lim)

    expenses = [
        ("Housing", "Monthly House Rent", 14000.00, "2026-10-02"),
        ("Food", "Groceries and Vegetables", 5400.00, "2026-10-05"),
        ("Food", "Dairy and Staples", 2200.00, "2026-10-14"),
        ("Utilities", "Electricity and Water Bill", 1850.00, "2026-10-08"),
        ("Utilities", "Broadband and Mobile Recharge", 950.00, "2026-10-10"),
        ("Transport", "Bus Pass and Fuel", 3450.00, "2026-10-15"),
        ("Healthcare", "Pharmacy and Checkup", 1400.00, "2026-10-18"),
        ("Education", "Books and Exam Fee", 2900.00, "2026-10-20"),
        ("Personal", "Clothing and Essential Care", 2100.00, "2026-10-22"),
        ("Miscellaneous", "Household Repairs", 1250.00, "2026-10-25"),
    ]
    for cat, desc, amt, dt in expenses:
        svc.add_expense(cat, desc, amt, dt)

    svc.add_savings_goal("Emergency Reserve Fund", 50000.00, 17000.00, "2027-03-31")
    svc.add_savings_goal("Semester Books & Skill Course", 12000.00, 6500.00, "2027-01-15")
    return demo_id
