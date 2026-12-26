from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from feed_output import ASSETS, write_snapshot


SEARCH_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
KEYWORDS = (
    "mathematical model",
    "dynamical systems",
    "systems biology",
    "sensitivity analysis",
    "machine learning",
)


def monthly_date_ranges(today):
    start = today - timedelta(days=364)
    while start <= today:
        next_month = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
        yield start, min(today, next_month - timedelta(days=1))
        start = next_month


def plain_text(value):
    return BeautifulSoup(value, "html.parser").get_text().strip()


def fetch_articles(session, today):
    keywords = " OR ".join(f'TITLE_ABS:"{keyword}"' for keyword in KEYWORDS)
    articles = {}
    for start, end in reversed(list(monthly_date_ranges(today))):
        response = session.get(
            SEARCH_URL,
            params={
                "query": f'SRC:PPR AND PUBLISHER:"bioRxiv" AND FIRST_PDATE:[{start} TO {end}] AND ({keywords})',
                "format": "json",
                "resultType": "core",
                "pageSize": 3,
            },
            timeout=(5, 25),
        )
        response.raise_for_status()
        for result in response.json()["resultList"]["result"]:
            doi = result["doi"]
            if doi in articles:
                continue
            posted = datetime.strptime(result["firstPublicationDate"], "%Y-%m-%d")
            articles[doi] = {
                "title": plain_text(result["title"]),
                "authors": result.get("authorString", ""),
                "doi": doi,
                "link": f"https://doi.org/{quote(doi)}",
                "abstract": plain_text(result.get("abstractText", "")),
                "posted": posted.strftime("%B %d, %Y"),
            }
    if not articles:
        raise RuntimeError("Europe PMC returned no bioRxiv matches for the past year; keeping the existing snapshot.")
    return list(articles.values())


if __name__ == "__main__":
    retries = Retry(total=3, backoff_factor=1, status_forcelist=(429, 500, 502, 503, 504))
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=retries))
        write_snapshot(ASSETS / "biorxiv.json", fetch_articles(session, datetime.now(timezone.utc).date()))
