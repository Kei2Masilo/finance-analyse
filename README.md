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

## Optional: Azure AI Document Intelligence

Turn this on to read PDF statements and scanned/photographed statements (PNG/JPG) more accurately.

1. In the Azure portal, create a **Document Intelligence** resource (the free F0 tier is enough to test).
2. Copy its **Endpoint** and **Key** (Keys and Endpoint page).
3. Set them as environment variables:
   ```bash
   export DOCUMENTINTELLIGENCE_ENDPOINT="https://YOUR-RESOURCE.cognitiveservices.azure.com/"
   export DOCUMENTINTELLIGENCE_API_KEY="your-key"
   ```
   - GitHub Codespaces: add them under Settings → Codespaces → Secrets instead.
   - Streamlit Community Cloud: add them under App settings → Secrets.
4. Run the app. You'll see "Azure Document Intelligence is ON" above the upload box.

**Never commit your key to GitHub.** Note that with Azure on, uploaded PDFs/images are sent to Microsoft for processing.
