"""Search biomedical literature through Europe PMC, with PubMed as a fallback.

Both services expose public REST APIs and do not require an API key for
ordinary educational use. Live access still depends on the user's network.
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

import requests

EUROPE_PMC_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
PUBMED_SEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_FETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
TAG_RE = re.compile(r"<[^>]+>")


@dataclass
class Paper:
    title: str
    authors: str
    journal: str
    year: str
    abstract: str
    url: str
    pmid: str = ""
    doi: str = ""
    source: str = ""
    open_access: bool = False
    summary: str = field(default="")

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def clean_text(text: str | None) -> str:
    """Remove HTML/XML tags and entities, then normalize whitespace."""
    if not text:
        return ""
    text = html.unescape(text)
    text = TAG_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def build_url(item: dict) -> str:
    """Prefer PubMed, then DOI, then the Europe PMC record itself."""
    if item.get("pmid"):
        return f"https://pubmed.ncbi.nlm.nih.gov/{item['pmid']}/"
    if item.get("doi"):
        return f"https://doi.org/{item['doi']}"
    if item.get("id") and item.get("source"):
        return f"https://europepmc.org/article/{item['source']}/{item['id']}"
    return ""


def parse_results(data: dict) -> list[Paper]:
    papers = []
    for item in data.get("resultList", {}).get("result", []):
        papers.append(Paper(
            title=clean_text(item.get("title")) or "Untitled",
            authors=clean_text(item.get("authorString")) or "Authors not listed",
            journal=clean_text(item.get("journalTitle")) or "Journal not listed",
            year=str(item.get("pubYear") or "n.d."),
            abstract=clean_text(item.get("abstractText")),
            url=build_url(item),
            pmid=str(item.get("pmid") or ""),
            doi=str(item.get("doi") or ""),
            source=str(item.get("source") or "EUROPE_PMC"),
            open_access=item.get("isOpenAccess") == "Y",
        ))
    return papers


def _pubmed_text(node: ET.Element | None) -> str:
    if node is None:
        return ""
    return clean_text("".join(node.itertext()))


def parse_pubmed_xml(xml_text: str) -> list[Paper]:
    """Convert PubMed E-utilities XML records to the shared Paper format."""
    root = ET.fromstring(xml_text)
    papers: list[Paper] = []
    for article in root.findall(".//PubmedArticle"):
        citation = article.find(".//MedlineCitation")
        article_node = citation.find(".//Article") if citation is not None else None
        if article_node is None:
            continue
        pmid = _pubmed_text(citation.find(".//PMID")) if citation is not None else ""
        title = _pubmed_text(article_node.find(".//ArticleTitle")) or "Untitled"
        author_names = []
        for author in article_node.findall(".//AuthorList/Author"):
            collective = _pubmed_text(author.find(".//CollectiveName"))
            name = collective or " ".join(filter(None, [
                _pubmed_text(author.find(".//LastName")),
                _pubmed_text(author.find(".//ForeName")),
            ]))
            if name:
                author_names.append(name)
        authors = ", ".join(author_names) or "Authors not listed"
        journal = _pubmed_text(article_node.find(".//Journal/Title")) or "Journal not listed"
        year = (_pubmed_text(article_node.find(".//JournalIssue/PubDate/Year"))
                or _pubmed_text(article_node.find(".//JournalIssue/PubDate/MedlineDate"))[:4]
                or "n.d.")
        abstract_parts = [clean_text("".join(x.itertext())) for x in article_node.findall(".//Abstract/AbstractText")]
        abstract = " ".join(part for part in abstract_parts if part)
        doi = ""
        for aid in article.findall(".//PubmedData/ArticleIdList/ArticleId"):
            if aid.attrib.get("IdType") == "doi":
                doi = _pubmed_text(aid)
                break
        papers.append(Paper(
            title=title, authors=authors, journal=journal, year=year,
            abstract=abstract,
            url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else (f"https://doi.org/{doi}" if doi else ""),
            pmid=pmid, doi=doi, source="PUBMED", open_access=False,
        ))
    return papers


def _pubmed_search(topic: str, max_results: int, from_year: int | None, timeout: int) -> list[Paper]:
    term = topic
    if from_year:
        term += f" AND {from_year}:3000[dp]"
    search_response = requests.get(
        PUBMED_SEARCH_URL,
        params={"db": "pubmed", "term": term, "retmax": max(1, min(max_results, 50)), "retmode": "json"},
        timeout=timeout,
    )
    search_response.raise_for_status()
    ids = search_response.json().get("esearchresult", {}).get("idlist", [])
    if not ids:
        return []
    fetch_response = requests.get(
        PUBMED_FETCH_URL,
        params={"db": "pubmed", "id": ",".join(ids), "retmode": "xml"},
        timeout=timeout,
    )
    fetch_response.raise_for_status()
    return parse_pubmed_xml(fetch_response.text)


def search_papers(
    topic: str,
    max_results: int = 10,
    only_with_abstract: bool = True,
    from_year: int | None = None,
    timeout: int = 20,
) -> list[Paper]:
    """Search Europe PMC first, then try PubMed if Europe PMC fails or is empty."""
    topic = topic.strip()
    if not topic:
        raise ValueError("Please enter a research topic.")

    query = topic
    if only_with_abstract:
        query += " AND HAS_ABSTRACT:y"
    if from_year:
        query += f" AND PUB_YEAR:[{from_year} TO 3000]"
    params = {
        "query": query, "format": "json", "resultType": "core",
        "pageSize": max(1, min(max_results, 50)), "sort": "RELEVANCE",
    }

    europe_error: Exception | None = None
    try:
        response = requests.get(EUROPE_PMC_URL, params=params, timeout=timeout)
        response.raise_for_status()
        papers = parse_results(response.json())
        if papers:
            return papers
    except (requests.RequestException, ValueError) as exc:
        europe_error = exc

    try:
        fallback_papers = _pubmed_search(topic, max_results, from_year, timeout)
        if only_with_abstract:
            fallback_papers = [p for p in fallback_papers if p.abstract]
        if fallback_papers:
            return fallback_papers
    except (requests.RequestException, ValueError, ET.ParseError) as pubmed_error:
        if europe_error:
            raise RuntimeError(
                "Europe PMC could not be reached and the PubMed fallback also failed. "
                f"Europe PMC: {europe_error}. PubMed: {pubmed_error}"
            ) from pubmed_error
        raise RuntimeError(f"Europe PMC returned no results; PubMed fallback failed: {pubmed_error}") from pubmed_error

    if europe_error:
        raise RuntimeError(
            "Europe PMC could not be reached, and the PubMed fallback returned no papers. "
            "Check your internet connection and try again. "
            f"Details: {europe_error}"
        ) from europe_error
    return []
