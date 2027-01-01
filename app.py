"""MedInsight AI - Streamlit interface.  Run with:  streamlit run app.py"""
import os

import pandas as pd
import streamlit as st

from medinsight import search_papers, summarize_paper

st.set_page_config(page_title="MedInsight AI", page_icon="🧬", layout="wide")

st.title("🧬 MedInsight AI")
st.caption("Biomedical research assistant. Europe PMC is searched first; PubMed is used as a fallback if needed.")
st.info(
    "Educational research tool. It is not medical advice and must not be used "
    "to diagnose or treat anyone."
)

with st.sidebar:
    st.header("Settings")
    max_results = st.slider("Number of papers", 3, 25, 8)
    from_year = st.number_input("Published from year (0 = any)", 0, 2100, 2020)
    use_llm = st.checkbox(
        "Use AI language model for summaries",
        value=False,
        help="Needs ANTHROPIC_API_KEY. Otherwise the free extractive summarizer is used.",
    )
    if use_llm and not os.getenv("ANTHROPIC_API_KEY"):
        st.warning("No ANTHROPIC_API_KEY found. Falling back to extractive summaries.")
    elif use_llm:
        st.info("AI summaries send each abstract to Anthropic and may incur API charges.")
    st.markdown("Data source: [Europe PMC](https://europepmc.org) (includes PubMed).")

topic = st.text_input("Research topic", placeholder="Artificial intelligence in cancer research")
go = st.button("Search", type="primary")

if go:
    try:
        with st.spinner("Searching Europe PMC..."):
            papers = search_papers(topic, max_results=max_results, from_year=from_year or None)
    except (ValueError, RuntimeError) as err:
        st.error(str(err))
        st.stop()

    if not papers:
        st.warning("No papers with abstracts found. Try broader keywords.")
        st.stop()

    with st.spinner("Summarizing abstracts..."):
        for p in papers:
            p.summary = summarize_paper(p, use_llm=use_llm)

    st.session_state["papers"] = papers

papers = st.session_state.get("papers", [])
if papers:
    st.subheader(f"{len(papers)} papers found")
    df = pd.DataFrame([p.to_dict() for p in papers])
    st.download_button(
        "Download results (CSV)",
        df.drop(columns=["abstract"]).to_csv(index=False).encode("utf-8"),
        "medinsight_results.csv",
        "text/csv",
    )
    for i, p in enumerate(papers, 1):
        with st.expander(f"{i}. {p.title}  ({p.year})"):
            st.markdown(f"**Authors:** {p.authors}")
            st.markdown(f"**Journal:** {p.journal}  |  **Source:** {p.source}  |  **Open access:** {'Yes' if p.open_access else 'No'}")
            st.markdown("**Summary**")
            st.write(p.summary)
            if p.url:
                st.markdown(f"**Source:** [{p.url}]({p.url})")
            st.markdown("**Original abstract**")
            st.caption(p.abstract or "Not available.")
