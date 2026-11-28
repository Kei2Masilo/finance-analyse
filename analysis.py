"""Core logic for the Personal Finance Analyser (no UI code in here)."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

import pandas as pd

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")

# Simple keyword -> category map (South African flavoured, easy to extend)
CATEGORY_KEYWORDS = {
    "Groceries": ["woolworths", "checkers", "shoprite", "pick n pay", "pnp", "spar", "food lover", "makro", "boxer"],
    "Transport & Fuel": ["engen", "shell", "bp ", "sasol", "caltex", "total", "uber", "bolt", "gautrain", "toll", "e-toll"],
    "Airtime & Data": ["vodacom", "mtn", "telkom", "cell c", "airtime", "data bundle", "rain", "afrihost", "vumatel"],
    "Subscriptions": ["netflix", "showmax", "spotify", "dstv", "youtube", "apple.com", "google *", "amazon prime", "microsoft"],
    "Eating Out": ["kfc", "mcdonald", "steers", "nando", "wimpy", "uber eats", "mr d", "restaurant", "cafe", "coffee", "vida"],
    "Insurance": ["insurance", "assurance", "old mutual", "sanlam", "discovery", "outsurance", "hollard", "momentum", "funeral"],
    "Loans & Credit": ["loan", "credit card", "instalment", "installment", "capitec credit", "finance", "wesbank", "mfc", "repayment"],
    "Rent & Housing": ["rent", "bond", "levy", "municipal", "rates", "eskom", "electricity", "prepaid power", "city of"],
    "Health": ["clicks", "dis-chem", "dischem", "pharmacy", "medical", "doctor", "hospital", "dentist"],
    "Education": ["school", "university", "college", "tuition", "unisa", "udemy", "coursera"],
    "Bank Fees": ["fee", "service charge", "monthly account", "admin charge", "cash withdrawal fee", "sms notif"],
    "Cash Withdrawals": ["atm", "cash withdrawal", "cash wdl"],
    "Tax": ["sars", "tax"],
    "Savings & Investments": ["savings", "investment", "tfsa", "easyequities", "satrix", "unit trust"],
}


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
def valid_email(email: str) -> bool:
    return bool(EMAIL_RE.match((email or "").strip()))


def clean_amount(value) -> float:
    """Turn things like 'R 1,234.56', '(500.00)', '1.234,56', '250.00 Dr' into floats."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if not s:
        return 0.0
    negative = (s.startswith("(") and s.endswith(")")) or s.startswith("-") or s.upper().endswith(("DR", "DR."))
    s = re.sub(r"[^\d.,]", "", s)
    if not s:
        return 0.0
    if "," in s and "." in s:
        # the separator that appears last is the decimal separator
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if re.search(r",\d{1,2}$", s) else s.replace(",", "")
    try:
        number = float(s)
    except ValueError:
        return 0.0
    return -number if negative else number


def categorise(description: str) -> str:
    text = (description or "").lower()
    for category, words in CATEGORY_KEYWORDS.items():
        if any(w in text for w in words):
            return category
    return "Other"


# --------------------------------------------------------------------------- #
# Reading bank statements
# --------------------------------------------------------------------------- #
def _promote_header(raw: pd.DataFrame) -> pd.DataFrame:
    """Find the row that looks like a header (contains 'date') and use it as columns."""
    raw = raw.dropna(how="all").reset_index(drop=True)
    for i in range(min(len(raw), 30)):
        cells = [str(c).strip().lower() for c in raw.iloc[i].tolist() if pd.notna(c)]
        if len(cells) >= 2 and any("date" in c for c in cells):
            df = raw.iloc[i + 1:].copy()
            df.columns = [str(c).strip() if pd.notna(c) else f"col{j}" for j, c in enumerate(raw.iloc[i])]
            return df.reset_index(drop=True)
    raise ValueError("Couldn't find a header row containing a 'Date' column.")


def _read_raw(uploaded_file) -> pd.DataFrame:
    name = uploaded_file.name.lower()
    if name.endswith(".csv"):
        return pd.read_csv(uploaded_file, header=None, dtype=str, sep=None, engine="python",
                           on_bad_lines="skip")
    if name.endswith((".xlsx", ".xls")):
        return pd.read_excel(uploaded_file, header=None, dtype=str)
    if name.endswith((".pdf", ".png", ".jpg", ".jpeg")):
        import azure_reader

        if azure_reader.azure_configured():
            return azure_reader.extract_tables(uploaded_file)
        if not name.endswith(".pdf"):
            raise ValueError("Reading photos/scans needs Azure Document Intelligence (see README).")
        import pdfplumber  # imported lazily so CSV/Excel users don't need it

        rows = []
        with pdfplumber.open(uploaded_file) as pdf:
            for page in pdf.pages:
                for table in page.extract_tables():
                    rows.extend(table)
        if not rows:
            raise ValueError("No tables found in the PDF. Please export your statement as CSV or Excel instead.")
        width = max(len(r) for r in rows)
        return pd.DataFrame([r + [None] * (width - len(r)) for r in rows], dtype=str)
    raise ValueError(f"Unsupported file type: {uploaded_file.name}")


def _find_col(columns, keywords):
    for col in columns:
        low = str(col).lower()
        if any(k in low for k in keywords):
            return col
    return None


def read_statement(uploaded_file) -> pd.DataFrame:
    """Return a tidy DataFrame with columns: date, description, amount (credits +, debits -)."""
    df = _promote_header(_read_raw(uploaded_file))
    cols = list(df.columns)

    date_col = _find_col(cols, ["date"])
    desc_col = _find_col(cols, ["description", "details", "narrative", "reference", "transaction", "memo"])
    debit_col = _find_col(cols, ["debit", "withdrawal", "money out", "paid out"])
    credit_col = _find_col(cols, ["credit", "deposit", "money in", "paid in"])
    amount_col = _find_col(cols, ["amount"])

    if date_col is None:
        raise ValueError("No 'Date' column found.")
    if amount_col is None and debit_col is None and credit_col is None:
        raise ValueError("No 'Amount' (or Debit/Credit) column found.")

    out = pd.DataFrame()
    iso = df[date_col].astype(str).str.match(r"^\s*\d{4}-\d{2}-\d{2}").mean() > 0.5
    out["date"] = pd.to_datetime(df[date_col], dayfirst=not iso, errors="coerce")
    out["description"] = df[desc_col].fillna("").astype(str) if desc_col else ""

    if amount_col is not None:
        out["amount"] = df[amount_col].map(clean_amount)
    else:
        debit = df[debit_col].map(clean_amount).abs() if debit_col else 0.0
        credit = df[credit_col].map(clean_amount).abs() if credit_col else 0.0
        out["amount"] = credit - debit

    out = out.dropna(subset=["date"])
    out = out[out["amount"] != 0]
    return out.reset_index(drop=True)


def combine_statements(files) -> pd.DataFrame:
    frames = [read_statement(f) for f in files]
    df = pd.concat(frames, ignore_index=True).drop_duplicates()
    df["month"] = df["date"].dt.to_period("M")
    df["category"] = [categorise(d) if a < 0 else "Income / Credits"
                      for d, a in zip(df["description"], df["amount"])]
    return df.sort_values("date").reset_index(drop=True)


# --------------------------------------------------------------------------- #
# Analysis
# --------------------------------------------------------------------------- #
@dataclass
class Profile:
    name: str
    email: str
    income: pd.DataFrame     # columns: Source, Monthly Amount
    expenses: pd.DataFrame   # columns: Category, Monthly Amount
    debts: pd.DataFrame      # columns: Debt, Balance, Monthly Payment, Interest Rate % (annual)


def _sum(df: pd.DataFrame, col: str) -> float:
    if df is None or df.empty or col not in df:
        return 0.0
    return float(pd.to_numeric(df[col], errors="coerce").fillna(0).sum())


def declared_summary(p: Profile) -> dict:
    income = _sum(p.income, "Monthly Amount")
    expenses = _sum(p.expenses, "Monthly Amount")
    debt_pay = _sum(p.debts, "Monthly Payment")
    total_debt = _sum(p.debts, "Balance")
    left_over = income - expenses - debt_pay
    return {
        "income": income,
        "expenses": expenses,
        "debt_payments": debt_pay,
        "total_debt": total_debt,
        "left_over": left_over,
        "dti": debt_pay / income if income else float("nan"),          # debt-to-income
        "savings_rate": left_over / income if income else float("nan"),
        "expense_ratio": expenses / income if income else float("nan"),
    }


def debt_payoff_table(debts: pd.DataFrame) -> pd.DataFrame:
    """Months to clear each debt at its current payment, plus interest paid. Sorted highest rate first."""
    rows = []
    if debts is None or debts.empty:
        return pd.DataFrame(columns=["Debt", "Balance", "Monthly Payment", "Rate %", "Months to clear", "Total interest"])
    for _, r in debts.iterrows():
        bal = float(pd.to_numeric(r.get("Balance"), errors="coerce") or 0)
        pay = float(pd.to_numeric(r.get("Monthly Payment"), errors="coerce") or 0)
        rate = float(pd.to_numeric(r.get("Interest Rate %"), errors="coerce") or 0)
        if bal <= 0:
            continue
        m = rate / 100 / 12
        if pay <= 0:
            months, interest = None, None
        elif m == 0:
            months, interest = math.ceil(bal / pay), 0.0
        elif pay <= bal * m:
            months, interest = None, None  # payment doesn't even cover interest
        else:
            n = -math.log(1 - bal * m / pay) / math.log(1 + m)
            months, interest = math.ceil(n), max(n * pay - bal, 0)
        rows.append({"Debt": r.get("Debt"), "Balance": bal, "Monthly Payment": pay, "Rate %": rate,
                     "Months to clear": months, "Total interest": interest})
    return pd.DataFrame(rows).sort_values("Rate %", ascending=False).reset_index(drop=True)


def statement_summary(df: pd.DataFrame) -> dict:
    monthly = df.groupby("month").agg(
        income=("amount", lambda s: s[s > 0].sum()),
        spending=("amount", lambda s: -s[s < 0].sum()),
    )
    monthly["net"] = monthly["income"] - monthly["spending"]
    spend = df[df["amount"] < 0].copy()
    spend["amount"] = -spend["amount"]
    by_cat = spend.groupby("category")["amount"].sum().sort_values(ascending=False)
    top_merchants = (spend.groupby("description")["amount"].agg(["sum", "count"])
                     .sort_values("sum", ascending=False).head(10))
    # "Recurring" = same description appearing in 3+ different months... or all months if fewer
    months_seen = spend.groupby("description")["month"].nunique()
    need = min(3, df["month"].nunique())
    recurring = spend[spend["description"].isin(months_seen[months_seen >= need].index)]
    recurring = (recurring.groupby("description")["amount"].mean().sort_values(ascending=False).head(10)
                 if need >= 2 else pd.Series(dtype=float))
    return {
        "months": df["month"].nunique(),
        "monthly": monthly,
        "avg_income": monthly["income"].mean(),
        "avg_spending": monthly["spending"].mean(),
        "avg_net": monthly["net"].mean(),
        "by_category": by_cat,
        "top_merchants": top_merchants,
        "recurring": recurring,
        "bank_fees": float(by_cat.get("Bank Fees", 0.0)),
        "cash": float(by_cat.get("Cash Withdrawals", 0.0)),
        "negative_months": int((monthly["net"] < 0).sum()),
    }


def build_insights(decl: dict, stmt: dict | None, payoff: pd.DataFrame) -> list[tuple[str, str]]:
    """Returns a list of (level, message) where level is 'good' | 'warn' | 'bad' | 'info'."""
    out: list[tuple[str, str]] = []
    dti = decl["dti"]
    if not math.isnan(dti):
        if dti > 0.43:
            out.append(("bad", f"Debt payments take {dti:.0%} of your declared income. Above ~43% is considered high risk by most lenders."))
        elif dti > 0.30:
            out.append(("warn", f"Debt payments take {dti:.0%} of your declared income, which is getting heavy (aim for under 30%)."))
        else:
            out.append(("good", f"Debt payments are {dti:.0%} of declared income, which is a healthy level."))
        sr = decl["savings_rate"]
        if sr < 0:
            out.append(("bad", f"Declared expenses + debt payments exceed income by R{-decl['left_over']:,.2f} per month."))
        elif sr < 0.10:
            out.append(("warn", f"Only {sr:.0%} of income is left after expenses and debt. Try work towards 10-20%."))
        else:
            out.append(("good", f"You keep about {sr:.0%} of income (R{decl['left_over']:,.2f}/month) after expenses and debt."))

    if not payoff.empty:
        stuck = payoff[payoff["Months to clear"].isna()]
        for _, r in stuck.iterrows():
            out.append(("bad", f"'{r['Debt']}': the monthly payment doesn't cover the interest, so the balance won't shrink."))
        top = payoff.iloc[0]
        out.append(("info", f"Debt-avalanche tip: put any extra money towards '{top['Debt']}' first, it has your highest interest rate ({top['Rate %']:.1f}%)."))

    if stmt:
        if stmt["avg_net"] < 0:
            out.append(("bad", f"Your statement shows you spent R{-stmt['avg_net']:,.2f} more than you earned in an average month."))
        if stmt["negative_months"]:
            out.append(("warn", f"{stmt['negative_months']} of {stmt['months']} month(s) ended with more money going out than coming in."))
        if decl["income"] and abs(stmt["avg_income"] - decl["income"]) / decl["income"] > 0.15:
            out.append(("warn", f"Declared income (R{decl['income']:,.0f}) differs from the statement average (R{stmt['avg_income']:,.0f}) by more than 15%."))
        total_spend = stmt["avg_spending"] * stmt["months"]
        if total_spend and stmt["bank_fees"] / total_spend > 0.01:
            out.append(("warn", f"Bank fees were R{stmt['bank_fees']:,.2f} over the period, so check whether a cheaper account suits you."))
        if total_spend and stmt["cash"] / total_spend > 0.15:
            out.append(("info", "Cash withdrawals are a big share of spending and are hard to track. Consider paying by card/app."))
        if stmt["avg_spending"] and decl["expenses"] + decl["debt_payments"]:
            declared_out = decl["expenses"] + decl["debt_payments"]
            if stmt["avg_spending"] > declared_out * 1.15:
                out.append(("warn", f"Actual spending (R{stmt['avg_spending']:,.0f}/month) is higher than what you declared (R{declared_out:,.0f}). Some expenses may be missing from your list."))
    return out


def health_score(decl: dict, stmt: dict | None) -> int:
    """Rough 0-100 score. It's a guide, not a credit score."""
    score = 100.0
    dti, sr = decl["dti"], decl["savings_rate"]
    if not math.isnan(dti):
        score -= min(max(dti - 0.20, 0) * 100, 35)
        score -= 25 if sr < 0 else (12 if sr < 0.10 else 0)
    if stmt:
        score -= min(stmt["negative_months"] * 8, 25)
        score -= 10 if stmt["avg_net"] < 0 else 0
    return int(max(min(score, 100), 0))


def report_text(p: Profile, decl: dict, stmt: dict | None, insights, score: int) -> str:
    lines = [f"Personal Finance Report for {p.name} <{p.email}>", "=" * 60,
             f"Financial health score: {score}/100", "",
             "DECLARED MONTHLY FIGURES",
             f"  Income:           R{decl['income']:,.2f}",
             f"  Expenses:         R{decl['expenses']:,.2f}",
             f"  Debt payments:    R{decl['debt_payments']:,.2f}",
             f"  Left over:        R{decl['left_over']:,.2f}",
             f"  Total debt owed:  R{decl['total_debt']:,.2f}", ""]
    if stmt:
        lines += [f"BANK STATEMENT ({stmt['months']} month(s))",
                  f"  Avg income:   R{stmt['avg_income']:,.2f}",
                  f"  Avg spending: R{stmt['avg_spending']:,.2f}",
                  f"  Avg net:      R{stmt['avg_net']:,.2f}", "", "  Spending by category:"]
        lines += [f"    {c:<24} R{v:,.2f}" for c, v in stmt["by_category"].items()]
        lines.append("")
    lines.append("INSIGHTS")
    lines += [f"  - {m}" for _, m in insights]
    return "\n".join(lines)
