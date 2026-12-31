"""Flask web application for Smart Financial Literacy and Budget Planner for Public."""

from __future__ import annotations

import os
import tempfile
from datetime import datetime
from pathlib import Path

from flask import (
    Flask,
    Response,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from budget_planner import (
    DEFAULT_CATEGORIES,
    BudgetDatabase,
    BudgetPlannerService,
    BudgetValidationError,
    ensure_demo_account_and_seed,
)

BASE_DIR = Path(__file__).resolve().parent

LITERACY_TIPS = [
    {
        "title": "50 / 30 / 20 Allocation Framework (NCFE)",
        "summary": "Divide monthly take-home income into 50% essential needs (rent, food, utilities, transport, healthcare), 30% personal & education obligations, and 20% dedicated savings.",
    },
    {
        "title": "Track Daily Cash & UPI Outflows (RBI Guidance)",
        "summary": "Small recurring purchases quickly add up. Recording every expense under a category prevents month-end balance surprises and helps separate needs from wants.",
    },
    {
        "title": "Early Warning Thresholds (85% Rule)",
        "summary": "Flagging categories when spending reaches 85% of the monthly limit gives enough time to adjust discretionary purchases before going over budget.",
    },
    {
        "title": "Build a 3-Month Emergency Reserve",
        "summary": "Keep basic household expenses in a separate emergency savings goal before taking on non-essential spending or high-interest debt.",
    },
]

QUIZ_QUESTIONS = [
    {
        "id": "q1",
        "question": "In the NCFE 50/30/20 budgeting rule, what share of monthly income is recommended for savings?",
        "options": ["10%", "20%", "30%", "50%"],
        "answer": "20%",
        "explanation": "The 50/30/20 framework allocates 50% to needs, 30% to wants/obligations, and 20% to savings.",
    },
    {
        "id": "q2",
        "question": "Which expense should be treated as an essential 'Need' rather than a 'Want'?",
        "options": [
            "Monthly house rent and electricity bill",
            "Impulse online shopping",
            "Streaming entertainment subscriptions",
            "Weekend restaurant outings",
        ],
        "answer": "Monthly house rent and electricity bill",
        "explanation": "Housing and basic utilities are essential living obligations.",
    },
    {
        "id": "q3",
        "question": "If your Food budget limit is Rs. 8,000 and you have spent Rs. 7,000 (87.5%), what alert should trigger?",
        "options": ["WITHIN BUDGET", "NEAR LIMIT", "AT LIMIT", "NO LIMIT SET"],
        "answer": "NEAR LIMIT",
        "explanation": "Spending at or above 85% of a planned limit triggers a NEAR LIMIT warning.",
    },
    {
        "id": "q4",
        "question": "How is Savings Rate percentage calculated in a monthly budget summary?",
        "options": [
            "(Total Expenses / Total Income) x 100",
            "(Remaining Balance / Total Income) x 100",
            "(Planned Budget / Total Expenses) x 100",
            "(Total Income - Planned Budget)",
        ],
        "answer": "(Remaining Balance / Total Income) x 100",
        "explanation": "Savings Rate measures the percentage of monthly income left after total expenses.",
    },
    {
        "id": "q5",
        "question": "Why should personal budget records be validated before saving to a database?",
        "options": [
            "To allow negative amounts in expense totals",
            "To block blank fields, bad dates, and invalid numbers early",
            "To hide monthly variance calculations",
            "To share bank passwords online",
        ],
        "answer": "To block blank fields, bad dates, and invalid numbers early",
        "explanation": "Input validation prevents corrupted totals and ensures reliable financial summaries.",
    },
]


def create_app(db_path: str | Path | None = None) -> Flask:
    app = Flask(__name__)
    app.secret_key = os.environ.get("SECRET_KEY", "jit-davangere-budget-planner-dev")

    default_db = (
        Path(tempfile.gettempdir()) / "budget_planner.db"
        if os.environ.get("VERCEL")
        else (BASE_DIR / "budget_planner.db")
    )
    resolved_db = Path(db_path or os.environ.get("DATABASE_PATH") or default_db)
    app.config["DATABASE_PATH"] = str(resolved_db)

    # Ensure database schema and demo dataset exist at startup.
    init_db = BudgetDatabase(resolved_db)
    try:
        demo_id = ensure_demo_account_and_seed(init_db, force_reset=False)
        app.config["DEMO_USER_ID"] = demo_id
    finally:
        init_db.close()

    def get_db() -> BudgetDatabase:
        if "db" not in g:
            g.db = BudgetDatabase(app.config["DATABASE_PATH"])
        return g.db

    def get_active_user() -> dict:
        if "active_user" in g:
            return g.active_user
        db = get_db()
        uid = session.get("user_id")
        if uid:
            svc = BudgetPlannerService(db, user_id=uid)
            user = svc.get_user_by_id(uid)
            if user:
                g.active_user = user
                return user
        demo_id = ensure_demo_account_and_seed(db, force_reset=False)
        g.active_user = {
            "id": demo_id,
            "username": "demo",
            "full_name": "Public Demo Household",
        }
        return g.active_user

    def get_service() -> BudgetPlannerService:
        user = get_active_user()
        return BudgetPlannerService(get_db(), user_id=user["id"])

    @app.teardown_appcontext
    def close_db(exception: BaseException | None) -> None:
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.context_processor
    def inject_globals() -> dict:
        user = get_active_user()
        return {
            "current_user": user,
            "is_demo_mode": user["username"] == "demo",
            "categories": DEFAULT_CATEGORIES,
            "today_iso": datetime.now().strftime("%Y-%m-%d"),
        }

    @app.route("/health")
    def health():
        return {"status": "ok"}, 200

    @app.route("/")
    def dashboard():
        svc = get_service()
        months = svc.list_available_months()
        selected_month = request.args.get("month") or months[0]
        try:
            summary = svc.calculate_monthly_summary(selected_month)
        except BudgetValidationError:
            selected_month = months[0]
            summary = svc.calculate_monthly_summary(selected_month)
        goals = svc.list_savings_goals()
        recent_expenses = svc.list_expenses(selected_month)[:6]
        return render_template(
            "dashboard.html",
            summary=summary,
            months=months,
            selected_month=selected_month,
            goals=goals,
            recent_expenses=recent_expenses,
        )

    @app.route("/transactions")
    def transactions():
        svc = get_service()
        months = svc.list_available_months()
        selected_month = request.args.get("month") or ""
        if selected_month:
            try:
                incomes = svc.list_incomes(selected_month)
                expenses = svc.list_expenses(selected_month)
            except BudgetValidationError:
                selected_month = ""
                incomes = svc.list_incomes()
                expenses = svc.list_expenses()
        else:
            incomes = svc.list_incomes()
            expenses = svc.list_expenses()

        default_date = (
            f"{months[0]}-15"
            if months and months[0] == "2026-10"
            else datetime.now().strftime("%Y-%m-%d")
        )
        return render_template(
            "transactions.html",
            incomes=incomes,
            expenses=expenses,
            months=months,
            selected_month=selected_month,
            default_date=default_date,
        )

    @app.route("/income/add", methods=["POST"])
    def add_income():
        svc = get_service()
        try:
            svc.add_income(
                request.form.get("source", ""),
                request.form.get("amount", ""),
                request.form.get("entry_date", ""),
            )
            flash("Income entry recorded.", "success")
        except BudgetValidationError as err:
            flash(f"Input Error: {err}", "error")
        return redirect(request.form.get("next") or url_for("transactions"))

    @app.route("/income/delete/<int:income_id>", methods=["POST"])
    def delete_income(income_id: int):
        svc = get_service()
        svc.delete_income(income_id)
        flash("Income record removed.", "success")
        return redirect(url_for("transactions"))

    @app.route("/expense/add", methods=["POST"])
    def add_expense():
        svc = get_service()
        try:
            svc.add_expense(
                request.form.get("category", ""),
                request.form.get("description", ""),
                request.form.get("amount", ""),
                request.form.get("entry_date", ""),
            )
            flash("Expense entry recorded.", "success")
        except BudgetValidationError as err:
            flash(f"Input Error: {err}", "error")
        return redirect(request.form.get("next") or url_for("transactions"))

    @app.route("/expense/delete/<int:expense_id>", methods=["POST"])
    def delete_expense(expense_id: int):
        svc = get_service()
        svc.delete_expense(expense_id)
        flash("Expense record removed.", "success")
        return redirect(url_for("transactions"))

    @app.route("/budgets")
    def budgets():
        svc = get_service()
        months = svc.list_available_months()
        selected_month = request.args.get("month") or months[0]
        try:
            budget_map = svc.get_budget_map(selected_month)
            summary = svc.calculate_monthly_summary(selected_month)
        except BudgetValidationError:
            selected_month = months[0]
            budget_map = svc.get_budget_map(selected_month)
            summary = svc.calculate_monthly_summary(selected_month)
        goals = svc.list_savings_goals()
        return render_template(
            "budgets.html",
            months=months,
            selected_month=selected_month,
            budget_map=budget_map,
            summary=summary,
            goals=goals,
        )

    @app.route("/budget/set", methods=["POST"])
    def set_budget():
        svc = get_service()
        month = request.form.get("month", "")
        category = request.form.get("category", "")
        limit_amount = request.form.get("limit_amount", "")
        try:
            svc.set_category_budget(month, category, limit_amount)
            flash(f"Monthly budget saved for {category} ({month}).", "success")
        except BudgetValidationError as err:
            flash(f"Input Error: {err}", "error")
        return redirect(url_for("budgets", month=month or None))

    @app.route("/goal/add", methods=["POST"])
    def add_goal():
        svc = get_service()
        try:
            svc.add_savings_goal(
                request.form.get("title", ""),
                request.form.get("target_amount", ""),
                request.form.get("saved_amount", "0"),
                request.form.get("target_date", ""),
            )
            flash("Savings goal added.", "success")
        except BudgetValidationError as err:
            flash(f"Input Error: {err}", "error")
        return redirect(url_for("budgets"))

    @app.route("/goal/contribute/<int:goal_id>", methods=["POST"])
    def contribute_goal(goal_id: int):
        svc = get_service()
        try:
            svc.add_goal_contribution(goal_id, request.form.get("amount", ""))
            flash("Savings goal updated.", "success")
        except BudgetValidationError as err:
            flash(f"Input Error: {err}", "error")
        return redirect(url_for("budgets"))

    @app.route("/goal/delete/<int:goal_id>", methods=["POST"])
    def delete_goal(goal_id: int):
        svc = get_service()
        svc.delete_savings_goal(goal_id)
        flash("Savings goal deleted.", "success")
        return redirect(url_for("budgets"))

    @app.route("/literacy", methods=["GET", "POST"])
    def literacy():
        quiz_result = None
        selected_answers = {}
        if request.method == "POST":
            score = 0
            details = []
            for q in QUIZ_QUESTIONS:
                chosen = request.form.get(q["id"], "")
                selected_answers[q["id"]] = chosen
                is_correct = chosen == q["answer"]
                if is_correct:
                    score += 1
                details.append(
                    {
                        "question": q["question"],
                        "chosen": chosen or "Not answered",
                        "answer": q["answer"],
                        "is_correct": is_correct,
                        "explanation": q["explanation"],
                    }
                )
            quiz_result = {
                "score": score,
                "total": len(QUIZ_QUESTIONS),
                "details": details,
            }
        return render_template(
            "literacy.html",
            tips=LITERACY_TIPS,
            questions=QUIZ_QUESTIONS,
            quiz_result=quiz_result,
            selected_answers=selected_answers,
        )

    @app.route("/about")
    def about():
        return render_template("about.html")

    @app.route("/export/csv")
    def export_csv():
        svc = get_service()
        months = svc.list_available_months()
        month = request.args.get("month") or months[0]
        try:
            csv_text = svc.render_summary_csv_text(month)
        except BudgetValidationError as err:
            flash(f"Export Error: {err}", "error")
            return redirect(url_for("dashboard"))
        return Response(
            csv_text,
            mimetype="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="budget_summary_{month}.csv"'
            },
        )

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            svc = get_service()
            try:
                user = svc.authenticate_user(
                    request.form.get("username", ""),
                    request.form.get("password", ""),
                )
                session["user_id"] = user["id"]
                flash(f"Signed in as {user['full_name']}.", "success")
                return redirect(url_for("dashboard"))
            except BudgetValidationError as err:
                flash(str(err), "error")
        return render_template("auth.html", mode="login")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            svc = get_service()
            try:
                uid = svc.register_user(
                    request.form.get("username", ""),
                    request.form.get("full_name", ""),
                    request.form.get("password", ""),
                )
                session["user_id"] = uid
                flash("Account created and signed in.", "success")
                return redirect(url_for("dashboard"))
            except BudgetValidationError as err:
                flash(str(err), "error")
        return render_template("auth.html", mode="register")

    @app.route("/logout")
    def logout():
        session.pop("user_id", None)
        flash("Switched back to Public Demo Mode.", "success")
        return redirect(url_for("dashboard"))

    @app.route("/demo/reset", methods=["POST"])
    def reset_demo():
        db = get_db()
        demo_id = ensure_demo_account_and_seed(db, force_reset=True)
        session["user_id"] = demo_id
        flash("Sample household budget (2026-10) restored.", "success")
        return redirect(url_for("dashboard", month="2026-10"))

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
