"""Automated unit and Flask integration tests for Smart Financial Budget Planner."""

import os
import tempfile
import unittest
from pathlib import Path

from app import create_app
from budget_planner import (
    BudgetDatabase,
    BudgetPlannerService,
    BudgetValidationError,
)


class TestSmartBudgetCore(unittest.TestCase):
    """Covers core validation, calculations, savings goals, and CSV export."""

    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_budget.db"
        self.db = BudgetDatabase(self.db_path)
        self.service = BudgetPlannerService(self.db)

    def tearDown(self) -> None:
        self.db.close()
        self.tmpdir.cleanup()

    def test_01_tables_exist(self) -> None:
        tables = {
            row[0]
            for row in self.db.conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        self.assertTrue(
            {"users", "incomes", "expenses", "budgets", "savings_goals"}.issubset(tables)
        )

    def test_02_add_valid_income(self) -> None:
        rid = self.service.add_income("Salary", 35000.00, "2026-10-01")
        self.assertGreater(rid, 0)
        summary = self.service.calculate_monthly_summary("2026-10")
        self.assertEqual(summary["total_income"], 35000.00)

    def test_03_add_valid_expense(self) -> None:
        rid = self.service.add_expense("Food", "Groceries", 2400.50, "2026-10-03")
        self.assertGreater(rid, 0)
        summary = self.service.calculate_monthly_summary("2026-10")
        self.assertEqual(summary["total_expenses"], 2400.50)

    def test_04_reject_empty_fields(self) -> None:
        with self.assertRaises(BudgetValidationError):
            self.service.add_income("   ", 5000.00, "2026-10-01")
        with self.assertRaises(BudgetValidationError):
            self.service.add_expense("Food", "", 500.00, "2026-10-01")

    def test_05_threshold_alerts_and_balance(self) -> None:
        self.service.add_income("Salary", 52500.00, "2026-10-01")
        self.service.set_category_budget("2026-10", "Transport", 3000.00)
        self.service.add_expense("Transport", "Fuel and Pass", 3450.00, "2026-10-15")
        summary = self.service.calculate_monthly_summary("2026-10")
        self.assertEqual(summary["remaining_balance"], 49050.00)
        status_map = {c["category"]: c["status"] for c in summary["categories"]}
        self.assertEqual(status_map["Transport"], "OVER BUDGET")

    def test_06_reject_invalid_amount_category_date(self) -> None:
        with self.assertRaises(BudgetValidationError):
            self.service.add_expense("Food", "Snacks", -250.00, "2026-10-10")
        with self.assertRaises(BudgetValidationError):
            self.service.add_income("Bonus", "abc", "2026-10-10")
        with self.assertRaises(BudgetValidationError):
            self.service.add_expense("Luxury", "Watch", 2000.00, "2026-10-10")
        with self.assertRaises(BudgetValidationError):
            self.service.add_income("Salary", 10000.00, "10-2026-01")

    def test_07_csv_export(self) -> None:
        self.service.add_income("Salary", 30000.00, "2026-10-01")
        self.service.set_category_budget("2026-10", "Food", 5000.00)
        self.service.add_expense("Food", "Groceries", 4000.00, "2026-10-05")
        csv_path = Path(self.tmpdir.name) / "summary.csv"
        out = self.service.export_summary_csv("2026-10", csv_path)
        self.assertTrue(out.exists())
        self.assertIn(
            "Food,5000.00,4000.00,1000.00,WITHIN BUDGET",
            out.read_text(encoding="utf-8"),
        )


class TestFlaskWebRoutes(unittest.TestCase):
    """Covers web pages, registration/login, transactions, quiz, and CSV export."""

    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "web_test.db"
        self.app = create_app(self.db_path)
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_08_pages_render_cleanly(self) -> None:
        for route in ["/", "/transactions", "/budgets", "/literacy", "/about", "/login", "/register", "/health"]:
            resp = self.client.get(route)
            self.assertEqual(resp.status_code, 200, f"Route failed: {route}")

    def test_09_demo_dashboard_totals_and_csv(self) -> None:
        resp = self.client.get("/?month=2026-10")
        html = resp.get_data(as_text=True)
        self.assertIn("52500.00", html)
        self.assertIn("35500.00", html)
        self.assertIn("17000.00", html)
        self.assertIn("OVER BUDGET", html)

        csv_resp = self.client.get("/export/csv?month=2026-10")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("Transport,3000.00,3450.00,-450.00,OVER BUDGET", csv_resp.get_data(as_text=True))

    def test_10_register_add_entry_and_quiz(self) -> None:
        reg = self.client.post(
            "/register",
            data={"full_name": "Sanjana", "username": "sanjana_test", "password": "pass123"},
            follow_redirects=True,
        )
        self.assertEqual(reg.status_code, 200)
        self.assertIn("Sanjana", reg.get_data(as_text=True))

        inc = self.client.post(
            "/income/add",
            data={"source": "Allowance", "amount": "15000", "entry_date": "2026-11-01"},
            follow_redirects=True,
        )
        self.assertIn("15000.00", inc.get_data(as_text=True))

        quiz = self.client.post(
            "/literacy",
            data={"q1": "20%", "q2": "Monthly house rent and electricity bill"},
        )
        self.assertIn("Quiz Score: 2 / 5", quiz.get_data(as_text=True))

    def test_11_vercel_uses_writable_temp_db(self) -> None:
        prev_vercel = os.environ.get("VERCEL")
        prev_db_env = os.environ.pop("DATABASE_PATH", None)
        os.environ["VERCEL"] = "1"
        try:
            vercel_app = create_app()
            expected_path = Path(tempfile.gettempdir()) / "budget_planner.db"
            self.assertEqual(Path(vercel_app.config["DATABASE_PATH"]), expected_path)
            resp = vercel_app.test_client().get("/health")
            self.assertEqual(resp.status_code, 200)
        finally:
            if prev_vercel is None:
                os.environ.pop("VERCEL", None)
            else:
                os.environ["VERCEL"] = prev_vercel
            if prev_db_env is not None:
                os.environ["DATABASE_PATH"] = prev_db_env


if __name__ == "__main__":
    unittest.main(verbosity=2)
