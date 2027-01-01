# MedInsight AI

MedInsight searches biomedical records and makes short, source-linked summaries of paper abstracts. It searches Europe PMC first and falls back to PubMed when needed.

> research and learning project, not a diagnostic tool. It does not provide medical advice or treatment recommendations.

## What it does

- Searches Europe PMC and PubMed by topic and publication year.
- Shows paper title, authors, journal, year, abstract, access status, and source link.
- Uses an extractive summary by default. It selects sentences from the abstract without rewriting them.
- Offers optional plain-language AI summaries through Anthropic. This requires an API key and may incur charges.
- Exports the displayed paper details and summaries as CSV.

## Run locally

Use Python 3.10 or newer.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open the local address printed by Streamlit. Search terms are sent to Europe PMC and, if needed, PubMed. Abstracts are sent to Anthropic only when AI summaries are enabled and an API key is configured.

To enable AI summaries in PowerShell:

```powershell
$env:ANTHROPIC_API_KEY = "your-key"
python -m streamlit run app.py
```

The default model is `claude-sonnet-5-6`. Set `MEDINSIGHT_MODEL` to use another model supported by your Anthropic account.

The Anthropic model ID follows Anthropic's [current model overview](https://platform.claude.com/docs/en/models/overview).

## Tests and notebook

```powershell
python -m pytest -q
```

Open [`notebooks/MedInsight_AI.ipynb`](notebooks/MedInsight_AI.ipynb) in Colab for a guided walkthrough. It uses the project code from this repository.

## Limits and privacy

- Summaries cover abstracts only, not full papers. Verify claims against the linked source.
- Extractive summaries can omit context. AI summaries can make mistakes even when prompted to stay within the abstract.
- Search and optional summarization depend on external services and an internet connection.
- This tool does not assess study quality, evidence strength, bias, or clinical relevance.
- Do not enter personal health information. Search terms go to the literature APIs, and abstracts go to Anthropic only in optional AI mode.

## Data source and license

The app uses the public [Europe PMC API](https://europepmc.org/Terms) and [NCBI PubMed E-utilities](https://www.ncbi.nlm.nih.gov/books/NBK25501/). The code is MIT licensed.
