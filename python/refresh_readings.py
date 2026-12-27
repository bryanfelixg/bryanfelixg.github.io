import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from feed_output import ASSETS, write_snapshot


TOPICS = {
    "mathematics": (("mathematical analysis", "applied mathematics", "numerical analysis"),
                    "mathematical analysis applied mathematics"),
    "pde": (("partial differential equation", "partial differential equations", "elliptic equations",
             "conservation laws"), "partial differential equations"),
    "ml": (("machine learning", "statistical learning"), "machine learning"),
    "piml": (("physics-informed", "physics informed", "neural operator", "neural operators",
              "scientific machine learning"), "physics-informed machine learning neural operators"),
    "systems-biology": (("systems biology", "cell migration", "reaction network", "reaction networks",
                         "cytoskeletal dynamics"), "systems biology mechanistic modeling"),
    "dynamical-systems": (("dynamical systems", "bifurcation analysis", "nonlinear dynamics"),
                          "dynamical systems nonlinear dynamics"),
    "math-education": (("mathematics education", "mathematics teaching", "mathematics pedagogy"),
                       "mathematics education"),
    "foundation-models": (("foundation model", "foundation models", "large language model",
                           "large language models", "multimodal foundation models"),
                          "foundation models large language models"),
}
LIMIT = 8
WINDOW = 180
JOURNAL_LIMIT = 3


def get_json(session, url, params):
    response = session.get(url, params=params, timeout=(5, 25))
    response.raise_for_status()
    return response.json()


def citation(doi, title, published, authors, venue):
    title = BeautifulSoup(title, "html.parser").get_text().strip()
    doi = doi.lower().strip()
    if not title or not doi.startswith("10.") or "/" not in doi:
        raise ValueError("Provider returned a citation without a title or valid DOI.")
    return {
        "doi": doi,
        "title": title,
        "date": published.isoformat(),
        "authors": authors,
        "venue": BeautifulSoup(venue, "html.parser").get_text().strip(),
        "link": f"https://doi.org/{quote(doi)}",
    }


def datacite_articles(session, topic, start, end):
    phrases, _ = TOPICS[topic]
    terms = " OR ".join(f'{field}:"{phrase}"' for phrase in phrases
                        for field in ("titles.title", "descriptions.description"))
    subject = ' AND subjects.subject:"FOS: Mathematics"' if topic == "mathematics" else ""
    data = get_json(session, "https://api.datacite.org/dois", {
        "query": f"prefix:10.48550 AND created:[{start} TO {end + timedelta(days=1)}]{subject} AND ({terms})",
        "sort": "-created",
        "page[size]": LIMIT * 2,
    })
    for record in data["data"]:
        item = record["attributes"]
        submitted = next((d["date"] for d in item["dates"] if d["dateType"] == "Submitted"), None)
        if submitted and item["doi"].lower().startswith("10.48550/arxiv."):
            yield citation(
                item["doi"], item["titles"][0]["title"], date.fromisoformat(submitted[:10]),
                "; ".join(creator["name"] for creator in item["creators"]), "arXiv",
            )


def crossref_articles(session, topic, start, end):
    _, query = TOPICS[topic]
    data = get_json(session, "https://api.crossref.org/works", {
        "query.bibliographic": query,
        "filter": f"type:journal-article,from-pub-date:{start},until-pub-date:{end}",
        "rows": LIMIT * 4,
        "select": "DOI,title,published,author,container-title",
    })
    venues = Counter()
    for item in data["message"]["items"]:
        parts = item.get("published", {}).get("date-parts", [[]])[0]
        if len(parts) != 3 or not item.get("title"):
            continue
        authors = [
            author.get("name") or " ".join(filter(None, (author.get("given"), author.get("family"))))
            for author in item.get("author", [])
        ]
        record = citation(
            item["DOI"], item["title"][0], date(*parts), "; ".join(filter(None, authors)),
            next(iter(item.get("container-title", [])), "Journal article"),
        )
        venue = record["venue"].casefold()
        if venues[venue] < JOURNAL_LIMIT:
            venues[venue] += 1
            yield record


def europe_pmc_articles(session, topic, start, end):
    phrases, _ = TOPICS[topic]
    terms = " OR ".join(f'TITLE_ABS:"{phrase}"' for phrase in phrases)
    data = get_json(session, "https://www.ebi.ac.uk/europepmc/webservices/rest/search", {
        "query": f'SRC:PPR AND PUBLISHER:"bioRxiv" AND FIRST_PDATE:[{start} TO {end}] AND ({terms}) sort_date:y',
        "format": "json",
        "resultType": "core",
        "pageSize": LIMIT * 2,
    })
    for item in data["resultList"]["result"]:
        if item.get("doi"):
            yield citation(
                item["doi"], item["title"], date.fromisoformat(item["firstPublicationDate"]),
                item.get("authorString", ""), "bioRxiv",
            )


SOURCES = {
    "arxiv": ("arxiv-readings.json", datacite_articles, TOPICS),
    "biorxiv": ("biorxiv-readings.json", europe_pmc_articles, ("systems-biology",)),
    "journals": ("journal-readings.json", crossref_articles, TOPICS),
}


def fetch_snapshot(session, source, today):
    _, lookup, topics = SOURCES[source]
    start = today - timedelta(days=WINDOW - 1)
    articles = {}
    missing = []
    for topic in topics:
        selected = set()
        for record in lookup(session, topic, start, today):
            doi = record["doi"]
            if not start.isoformat() <= record["date"] <= today.isoformat() or doi in selected:
                continue
            selected.add(doi)
            entry = articles.setdefault(doi, {**record, "topics": []})
            entry["topics"].append(topic)
            if len(selected) == LIMIT:
                break
        if not selected:
            missing.append(topic)
    if not articles:
        raise RuntimeError(f"{source} returned no usable citations; keeping the existing snapshot.")
    if missing:
        print(f"{source}: No recent citations for {', '.join(missing)}.")
    return {
        "refreshed": today.isoformat(),
        "articles": sorted(articles.values(), key=lambda article: (article["date"], article["doi"]), reverse=True),
    }


def main():
    parser = argparse.ArgumentParser(description="Refresh one saved readings source.")
    parser.add_argument("source", choices=SOURCES)
    source = parser.parse_args().source
    retry = Retry(
        total=2, backoff_factor=2,
        status_forcelist=(429, 500, 502, 503, 504),
    )
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=retry))
        snapshot = fetch_snapshot(session, source, datetime.now(timezone.utc).date())
    write_snapshot(ASSETS / SOURCES[source][0], snapshot)
    print(f"{source}: saved {len(snapshot['articles'])} citations.")


if __name__ == "__main__":
    main()
