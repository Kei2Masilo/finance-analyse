"""Personal Finance Analyser - run with:  streamlit run app.py"""
import pandas as pd
import streamlit as st

import analysis as fa

st.set_page_config(page_title="Personal Finance Analyser", page_icon="💰", layout="wide")
st.title("💰 Personal Finance Analyser")
st.caption("Your data is processed in memory only and is never saved or sent anywhere.")

# ---------------- 1. About you ---------------- #
st.header("1. About you")
c1, c2 = st.columns(2)
name = c1.text_input("Full name")
email = c2.text_input("Email address")

# ---------------- 2. Income / expenses / debts ---------------- #
st.header("2. Your monthly numbers (in Rands)")
st.write("Click a table and add rows with the **+** at the bottom. Delete a row by selecting it and pressing Delete.")

t1, t2, t3 = st.tabs(["Income", "Expenses", "Debts"])
with t1:
    income_df = st.data_editor(
        pd.DataFrame({"Source": ["Salary"], "Monthly Amount": [0.0]}),
        num_rows="dynamic", use_container_width=True, key="income",
        column_config={"Monthly Amount": st.column_config.NumberColumn(min_value=0.0, format="R %.2f")})
with t2:
    expense_df = st.data_editor(
        pd.DataFrame({"Category": ["Rent", "Groceries", "Transport"], "Monthly Amount": [0.0, 0.0, 0.0]}),
        num_rows="dynamic", use_container_width=True, key="expenses",
        column_config={"Monthly Amount": st.column_config.NumberColumn(min_value=0.0, format="R %.2f")})
with t3:
    debt_df = st.data_editor(
        pd.DataFrame({"Debt": ["Credit card"], "Balance": [0.0], "Monthly Payment": [0.0],
                      "Interest Rate %": [0.0]}),
        num_rows="dynamic", use_container_width=True, key="debts",
        column_config={
            "Balance": st.column_config.NumberColumn(min_value=0.0, format="R %.2f"),
            "Monthly Payment": st.column_config.NumberColumn(min_value=0.0, format="R %.2f"),
            "Interest Rate %": st.column_config.NumberColumn(min_value=0.0, max_value=100.0,
                                                             help="Annual interest rate"),
        })

# ---------------- 3. Bank statements ---------------- #
st.header("3. Upload your bank statement(s)")
st.write("Upload **1 to 6 months** of statements (one file covering all months, or one file per month). "
         "CSV or Excel work best; PDF works if the statement contains tables.")
import azure_reader
st.caption("🟢 Azure Document Intelligence is ON (PDFs and scans are read by Azure)." if azure_reader.azure_configured()
           else "⚪ Azure Document Intelligence is off. PDFs use the basic local reader.")
files = st.file_uploader("Bank statement files", type=["csv", "xlsx", "xls", "pdf", "png", "jpg", "jpeg"], accept_multiple_files=True)

# ---------------- Analyse ---------------- #
if st.button("Analyse my finances", type="primary"):
    errors = []
    if not name.strip():
        errors.append("Please enter your name.")
    if not fa.valid_email(email):
        errors.append("Please enter a valid email address.")
    if fa.declared_summary(fa.Profile(name, email, income_df, expense_df, debt_df))["income"] <= 0:
        errors.append("Please enter at least one income amount greater than 0.")
    if not files:
        errors.append("Please upload at least one bank statement.")
    if errors:
        for e in errors:
            st.error(e)
        st.stop()

    try:
        tx = fa.combine_statements(files)
    except Exception as exc:  # show a friendly message instead of a traceback
        st.error(f"Could not read your statement: {exc}")
        st.stop()

    n_months = tx["month"].nunique()
    if n_months > 6:
        st.error(f"Your statements cover {n_months} months. Please upload no more than 6.")
        st.stop()
    if tx.empty:
        st.error("No transactions were found in the uploaded file(s).")
        st.stop()

    profile = fa.Profile(name.strip(), email.strip(), income_df, expense_df, debt_df)
    decl = fa.declared_summary(profile)
    stmt = fa.statement_summary(tx)
    payoff = fa.debt_payoff_table(debt_df)
    insights = fa.build_insights(decl, stmt, payoff)
    score = fa.health_score(decl, stmt)

    st.divider()
    st.header(f"📊 Analysis for {profile.name}")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Health score", f"{score}/100")
    m2.metric("Left over (declared)", f"R{decl['left_over']:,.0f}")
    m3.metric("Debt-to-income", "n/a" if pd.isna(decl["dti"]) else f"{decl['dti']:.0%}")
    m4.metric("Total debt", f"R{decl['total_debt']:,.0f}")

    st.subheader("Key insights")
    icons = {"good": st.success, "warn": st.warning, "bad": st.error, "info": st.info}
    for level, msg in insights:
        icons[level](msg)

    st.subheader(f"Bank statement ({n_months} month{'s' if n_months > 1 else ''})")
    s1, s2, s3 = st.columns(3)
    s1.metric("Avg monthly income", f"R{stmt['avg_income']:,.0f}")
    s2.metric("Avg monthly spending", f"R{stmt['avg_spending']:,.0f}")
    s3.metric("Avg monthly net", f"R{stmt['avg_net']:,.0f}")

    chart_df = stmt["monthly"][["income", "spending"]].copy()
    chart_df.index = chart_df.index.astype(str)
    st.bar_chart(chart_df)

    left, right = st.columns(2)
    with left:
        st.write("**Spending by category**")
        st.bar_chart(stmt["by_category"])
    with right:
        st.write("**Biggest spending items**")
        st.dataframe(stmt["top_merchants"].rename(columns={"sum": "Total (R)", "count": "Times"}),
                     use_container_width=True)
    if not stmt["recurring"].empty:
        st.write("**Likely recurring payments (average per month)**")
        st.dataframe(stmt["recurring"].rename("Avg (R)"), use_container_width=True)

    if not payoff.empty:
        st.subheader("Debt payoff outlook")
        st.dataframe(payoff, use_container_width=True)
        st.caption("'Months to clear' assumes you keep paying the same amount. Blank = payment doesn't cover interest.")

    with st.expander("See all transactions"):
        st.dataframe(tx.drop(columns=["month"]), use_container_width=True)

    st.download_button("Download report (.txt)",
                       fa.report_text(profile, decl, stmt, insights, score),
                       file_name="finance_report.txt")
    st.caption("This is a general guide, not financial advice.")
