import json
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import requests

import arxiv_script
import biorxiv_script
from feed_output import write_snapshot


class ArxivTest(unittest.TestCase):
    def test_qualified_search_and_https_citation(self):
        result = Mock(
            title=r"A title with $x^2$",
            summary=r"Display math $$\sum_i x_i$$ and inline $n$.",
            published=datetime(2024, 2, 29, tzinfo=timezone.utc),
            authors=["A. Author"],
        )
        result.get_short_id.return_value = "2402.12345v1"
        client = Mock()
        client.results.side_effect = lambda search: iter([result])

        sections = arxiv_script.fetch_articles(client, date(2024, 3, 1))

        self.assertEqual(set(sections), {"last_month", "last_year", "last_5_years", "all_time"})
        search = client.results.call_args_list[0].args[0]
        self.assertIn('all:"dynamical systems"', search.query)
        self.assertIn("cat:math.AP OR cat:math.CA", search.query)
        self.assertIn("submittedDate:[202401310000 TO 202403012359]", search.query)
        self.assertEqual(sections["last_month"], [{
            "title": r"A title with \(x^2\)",
            "year": "February 2024",
            "date": "2024-02-29",
            "authors": "A. Author",
            "abstract": r"Display math \[\sum_i x_i\] and inline \(n\).",
            "link": "https://arxiv.org/abs/2402.12345v1",
        }])


class BiorxivTest(unittest.TestCase):
    def test_month_slices_cover_one_year_including_leap_day(self):
        today = date(2024, 3, 2)
        ranges = list(biorxiv_script.monthly_date_ranges(today))
        self.assertEqual(ranges[0][0], today - timedelta(days=364))
        self.assertEqual(ranges[-2:], [(date(2024, 2, 1), date(2024, 2, 29)), (date(2024, 3, 1), today)])
        for (_, end), (next_start, _) in zip(ranges, ranges[1:]):
            self.assertEqual(next_start, end + timedelta(days=1))

    def test_search_deduplicates_metadata_and_passes_http_errors_through(self):
        today = date(2024, 3, 2)
        session = Mock()
        response = session.get.return_value
        response.json.return_value = {"resultList": {"result": [{
            "title": "Modeling <i>A. thaliana</i>",
            "authorString": "A. Author",
            "doi": "10.1101/2024.03.01.123456",
            "firstPublicationDate": "2024-03-01",
            "abstractText": "Measured A &amp; B.",
        }]}}

        articles = biorxiv_script.fetch_articles(session, today)

        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0]["title"], "Modeling A. thaliana")
        self.assertEqual(articles[0]["abstract"], "Measured A & B.")
        self.assertEqual(articles[0]["link"], "https://doi.org/10.1101/2024.03.01.123456")
        params = session.get.call_args_list[0].kwargs["params"]
        self.assertIn('PUBLISHER:"bioRxiv" AND FIRST_PDATE:[2024-03-01 TO 2024-03-02]', params["query"])
        self.assertEqual(params["pageSize"], 3)

        response.raise_for_status.side_effect = requests.HTTPError("Service unavailable")
        with self.assertRaises(requests.HTTPError):
            biorxiv_script.fetch_articles(session, today)


class SnapshotTest(unittest.TestCase):
    def test_failed_replace_keeps_previous_snapshot(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "feed.json"
            write_snapshot(path, ["original"])
            with patch.object(Path, "replace", side_effect=PermissionError), self.assertRaises(PermissionError):
                write_snapshot(path, ["replacement"])

            self.assertEqual(json.loads(path.read_text()), ["original"])
            self.assertEqual(list(Path(directory).iterdir()), [path])
