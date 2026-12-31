# Smart Financial Literacy and Budget Planner for Public

A personal finance and financial literacy web application built with **Python Flask**, **SQLite**, **HTML/CSS**, and **Vanilla JavaScript**.

Developed for the VTU Bachelor of Engineering (CS&E) project at **Jain Institute of Technology, Davangere**.

## Features

- **User Accounts & Public Demo Mode**: Register personal accounts (`users` table with salted password hashes) or explore immediately with the pre-seeded October 2026 household demo dataset.
- **Income & Expense Ledger**: Record dated income sources and categorize expenses across 8 standard household categories (`Food`, `Housing`, `Utilities`, `Transport`, `Healthcare`, `Education`, `Personal`, `Miscellaneous`).
- **Monthly Budget Limits & Threshold Alerts**: Set `YYYY-MM` category spending caps via SQLite upsert and receive automatic alerts (`WITHIN BUDGET`, `NEAR LIMIT` at 85%+, `AT LIMIT`, `OVER BUDGET`).
- **Visual Analytics & CSV Export**: Monochrome Canvas 2D charts for Planned vs. Actual spending and Income vs. Savings split, plus one-click CSV summary download and print view.
- **Savings Goals & Financial Literacy**: Track personal savings targets alongside an interactive NCFE 50/30/20 allocation calculator, RBI/NCFE guidelines, and a 5-question financial literacy quiz.

## Project Structure

- `app.py` - Flask routes, request handling, and session management
- `budget_planner.py` - `BudgetValidationError`, `BudgetDatabase`, and `BudgetPlannerService`
- `templates/` - Minimalist HTML templates (`base.html`, `dashboard.html`, `transactions.html`, `budgets.html`, `literacy.html`, `about.html`, `auth.html`)
- `static/` - `style.css` and `app.js` (Canvas charts, live filtering, and 50/30/20 calculator)
- `test_app.py` - Automated `unittest` suite covering core logic and web routes
- `vercel.json` - Vercel Fluid Compute Python/Flask configuration
- `render.yaml` / `Procfile` - Render deployment configuration

## Local Setup

```bash
pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000` in your browser.

To run the automated tests:

```bash
python -m unittest test_app -v
```

## Deploy on Vercel

1. Push this repository to GitHub (`https://github.com/ChallaGullasanjana/smart-financial-budget-planner`).
2. On [Vercel](https://vercel.com/new), import `ChallaGullasanjana/smart-financial-budget-planner`.
3. Vercel automatically detects `app.py` (Flask) and `requirements.txt`, enables Fluid Compute via `vercel.json`, and serves the live app. When running on Vercel (`VERCEL=1`), SQLite writes cleanly to `/tmp/budget_planner.db` and seeds the sample household data automatically.

## Deploy on Render

1. Push this repository to GitHub (`https://github.com/ChallaGullasanjana`).
2. On [Render](https://render.com), choose **New +** -> **Blueprint** (uses `render.yaml`) or **Web Service** connected to your repository.
3. Render automatically builds with `pip install -r requirements.txt` and starts the app with `gunicorn app:app`.
