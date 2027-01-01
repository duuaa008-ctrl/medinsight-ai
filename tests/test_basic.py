from medinsight.search import clean_text, parse_results, build_url
from medinsight.summarize import summarize_paper, extractive_summary, NO_ABSTRACT_MSG
from medinsight.search import Paper

SAMPLE = {
    "resultList": {"result": [
        {"title": "AI in <i>cancer</i> research", "authorString": "Khan A, Ali B",
         "journalTitle": "Nature Medicine", "pubYear": "2024", "pmid": "123456",
         "abstractText": "<h4>Background</h4> Cancer is a major disease. Machine learning can find patterns in imaging. "
                         "We reviewed 40 studies of deep learning. Most studies used retrospective data. "
                         "Deep learning improved detection in several settings. External validation was often missing.",
         "isOpenAccess": "Y", "source": "MED", "id": "123456"},
        {"title": "No abstract paper", "doi": "10.1/xyz", "source": "MED", "id": "9"},
    ]}
}

def test_clean_text():
    assert clean_text("<b>Hello</b>   &amp; world") == "Hello & world"
    assert clean_text("&lt;p&gt;A &amp; B&lt;/p&gt;") == "A & B"

def test_parse_and_urls():
    papers = parse_results(SAMPLE)
    assert len(papers) == 2
    assert papers[0].title == "AI in cancer research"
    assert papers[0].url == "https://pubmed.ncbi.nlm.nih.gov/123456/"
    assert papers[1].url == "https://doi.org/10.1/xyz"

def test_summary_is_grounded():
    papers = parse_results(SAMPLE)
    summary = summarize_paper(papers[0])
    for sentence in summary.split(". "):
        assert sentence.strip(". ")[:20] in papers[0].abstract

def test_missing_abstract_is_flagged():
    papers = parse_results(SAMPLE)
    assert summarize_paper(papers[1]) == NO_ABSTRACT_MSG


def test_pubmed_xml_parser():
    from medinsight.search import parse_pubmed_xml
    xml = '''<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>987</PMID><Article>
    <ArticleTitle>AI in medicine</ArticleTitle><Journal><Title>Test Journal</Title><JournalIssue><PubDate><Year>2025</Year></PubDate></JournalIssue></Journal>
    <AuthorList><Author><LastName>Khan</LastName><ForeName>A</ForeName></Author></AuthorList>
    <Abstract><AbstractText>Artificial intelligence is studied.</AbstractText></Abstract>
    </Article></MedlineCitation></PubmedArticle></PubmedArticleSet>'''
    papers = parse_pubmed_xml(xml)
    assert len(papers) == 1
    assert papers[0].pmid == "987"
    assert papers[0].title == "AI in medicine"
    assert papers[0].abstract == "Artificial intelligence is studied."
    assert papers[0].source == "PUBMED"


def test_search_uses_pubmed_when_europe_pmc_fails(monkeypatch):
    import requests
    import medinsight.search as search

    class Response:
        def __init__(self, json_data=None, text=""):
            self._json = json_data
            self.text = text
        def raise_for_status(self):
            return None
        def json(self):
            return self._json

    calls = {"count": 0}
    xml = '''<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>987</PMID><Article>
    <ArticleTitle>Fallback paper</ArticleTitle><Journal><Title>Test Journal</Title><JournalIssue><PubDate><Year>2025</Year></PubDate></JournalIssue></Journal>
    <Abstract><AbstractText>Fallback abstract text.</AbstractText></Abstract>
    </Article></MedlineCitation></PubmedArticle></PubmedArticleSet>'''
    def fake_get(url, **kwargs):
        calls["count"] += 1
        if url == search.EUROPE_PMC_URL:
            raise requests.ConnectionError("offline")
        if url == search.PUBMED_SEARCH_URL:
            return Response({"esearchresult": {"idlist": ["987"]}})
        if url == search.PUBMED_FETCH_URL:
            return Response(text=xml)
        raise AssertionError(url)

    monkeypatch.setattr(search.requests, "get", fake_get)
    papers = search.search_papers("AI medicine")
    assert len(papers) == 1
    assert papers[0].source == "PUBMED"
    assert calls["count"] == 3


def test_llm_failure_falls_back_without_showing_error(monkeypatch):
    import medinsight.summarize as summarize

    paper = parse_results(SAMPLE)[0]
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    def fail(_paper):
        raise RuntimeError("private detail")

    monkeypatch.setattr(summarize, "llm_summary", fail)
    result = summarize.summarize_paper(paper, use_llm=True)
    assert result.startswith(extractive_summary(paper.abstract))
    assert "AI summary unavailable" in result
    assert "private detail" not in result
