"""Optional: read bank statements / payslips with Azure AI Document Intelligence.

Set these two environment variables (or Streamlit secrets) to switch it on:
    DOCUMENTINTELLIGENCE_ENDPOINT   e.g. https://my-resource.cognitiveservices.azure.com/
    DOCUMENTINTELLIGENCE_API_KEY    your key

If they are not set, the app falls back to the free local PDF reader (pdfplumber).
We use the general "prebuilt-layout" model because Microsoft's prebuilt bank-statement
and pay-stub models are US-focused, while layout works on any bank's format.
"""
from __future__ import annotations

import os

import pandas as pd


def _get_setting(name: str) -> str | None:
    value = os.environ.get(name)
    if value:
        return value
    try:  # Streamlit Community Cloud secrets
        import streamlit as st

        return st.secrets.get(name)
    except Exception:
        return None


def azure_configured() -> bool:
    return bool(_get_setting("DOCUMENTINTELLIGENCE_ENDPOINT") and _get_setting("DOCUMENTINTELLIGENCE_API_KEY"))


def tables_to_dataframe(result) -> pd.DataFrame:
    """Stack every table Azure found into one raw DataFrame (header not yet identified)."""
    rows: list[list[str | None]] = []
    for table in (result.tables or []):
        grid = [[None] * table.column_count for _ in range(table.row_count)]
        for cell in table.cells:
            text = (cell.content or "").replace("\n", " ").strip()
            grid[cell.row_index][cell.column_index] = text or None
        rows.extend(grid)
    if not rows:
        raise ValueError("Azure didn't find any tables in this document. Try a clearer scan or a CSV export.")
    width = max(len(r) for r in rows)
    return pd.DataFrame([r + [None] * (width - len(r)) for r in rows], dtype=str)


def extract_tables(uploaded_file) -> pd.DataFrame:
    """Send a PDF/image to Azure and return its tables as a raw DataFrame."""
    from azure.ai.documentintelligence import DocumentIntelligenceClient
    from azure.ai.documentintelligence.models import AnalyzeDocumentRequest
    from azure.core.credentials import AzureKeyCredential

    client = DocumentIntelligenceClient(
        endpoint=_get_setting("DOCUMENTINTELLIGENCE_ENDPOINT"),
        credential=AzureKeyCredential(_get_setting("DOCUMENTINTELLIGENCE_API_KEY")),
    )
    uploaded_file.seek(0)
    data = uploaded_file.read()
    poller = client.begin_analyze_document("prebuilt-layout", body=AnalyzeDocumentRequest(bytes_source=data))
    return tables_to_dataframe(poller.result())
