# 💰 Personal Finance Analyser

A Streamlit app where you enter your name and email, list your **income, expenses and debts**, upload **1-6 months of bank statements**, and get an analysis:

- Financial health score (0-100)
- Debt-to-income ratio and money left over each month
- Declared figures vs. what your statement actually shows
- Spending by category, biggest items, likely recurring payments
- Debt payoff outlook (months to clear, interest paid, highest-interest-first tip)
- Downloadable text report

## Run it

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Statement format

CSV or Excel with a header row containing a **Date** column and either an **Amount** column (debits negative) or separate **Debit / Credit** columns. See `sample_statement.csv`. PDF works only when the statement has real tables.

## Privacy

Everything is processed in memory. Nothing is saved or sent anywhere. The `.gitignore` blocks CSV/Excel/PDF files so you don't accidentally commit real statements.

## Customising

Add merchants to `CATEGORY_KEYWORDS` in `analysis.py` to improve categorisation.

*General guidance only, not financial advice.*
