import re
from datetime import datetime, timedelta, timezone

import arxiv

from feed_output import ASSETS, write_snapshot


KEYWORDS = (
    "mathematical model",
    "machine learning",
    "dynamical systems",
    "mathematical biology",
    "sensitivity analysis",
    "recreational mathematics",
    "communication of mathematics",
)
CATEGORIES = ("q-bio.*", "cs.LG", "math.DS", "math.AP", "math.CA", "math.HO")


def format_latex(text):
    def convert(match):
        if match[1] is not None:
            return rf"\[{match[1]}\]"
        return rf"\({match[2]}\)"

    return re.sub(r"\$\$(.+?)\$\$|\$(.+?)\$", convert, text, flags=re.DOTALL)


def fetch_articles(client, today):
    keywords = " OR ".join(f'all:"{keyword}"' for keyword in KEYWORDS)
    categories = " OR ".join(f"cat:{category}" for category in CATEGORIES)
    starts = {
        "last_month": (today - timedelta(days=30)).strftime("%Y%m%d"),
        "last_year": (today - timedelta(days=365)).strftime("%Y%m%d"),
        "last_5_years": (today - timedelta(days=5 * 365)).strftime("%Y%m%d"),
        "all_time": "19900101",
    }
    articles = {}
    for section, start in starts.items():
        query = f"({keywords}) AND ({categories}) AND submittedDate:[{start}0000 TO {today:%Y%m%d}2359]"
        search = arxiv.Search(query=query, max_results=5, sort_by=arxiv.SortCriterion.Relevance)
        articles[section] = [
            {
                "title": format_latex(result.title),
                "year": result.published.strftime("%B %Y"),
                "date": result.published.strftime("%Y-%m-%d"),
                "authors": ", ".join(str(author) for author in result.authors),
                "abstract": format_latex(result.summary),
                "link": f"https://arxiv.org/abs/{result.get_short_id()}",
            }
            for result in client.results(search)
        ]
    if not articles["all_time"]:
        raise RuntimeError("arXiv returned no all-time matches; keeping the existing snapshot.")
    return articles


if __name__ == "__main__":
    client = arxiv.Client(page_size=5)
    write_snapshot(ASSETS / "articles.json", fetch_articles(client, datetime.now(timezone.utc).date()))
