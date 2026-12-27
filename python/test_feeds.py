import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import requests

import refresh_readings as readings
from feed_output import write_snapshot


class ReadingsTest(unittest.TestCase):
    def test_arxiv_uses_datacite_and_the_submission_date(self):
        session = Mock()
        session.get.return_value.json.return_value = {"data": [{"attributes": {
            "doi": "10.48550/ARXIV.2402.12345",
            "titles": [{"title": "An equation for $x$"}],
            "creators": [{"name": "Author, A."}],
            "dates": [{"date": "2024-02-29T15:00:00Z", "dateType": "Submitted"}],
        }}]}
        records = list(readings.datacite_articles(session, "mathematics", date(2024, 1, 1), date(2024, 3, 1)))
        args, kwargs = session.get.call_args
        self.assertEqual(args[0], "https://api.datacite.org/dois")
        self.assertIn("prefix:10.48550 AND created:[2024-01-01 TO 2024-03-02]", kwargs["params"]["query"])
        self.assertIn('subjects.subject:"FOS: Mathematics"', kwargs["params"]["query"])
        self.assertEqual(records, [{
            "doi": "10.48550/arxiv.2402.12345",
            "title": "An equation for $x$",
            "date": "2024-02-29",
            "authors": "Author, A.",
            "venue": "arXiv",
            "link": "https://doi.org/10.48550/arxiv.2402.12345",
        }])

    def test_crossref_discovers_journals_but_skips_imprecise_dates(self):
        session = Mock()
        item = {
            "DOI": "10.1234/education",
            "title": ["Learning geometry"],
            "published": {"date-parts": [[2024, 2, 29]]},
            "author": [{"given": "A.", "family": "Author"}],
            "container-title": ["Mathematics &amp; Education"],
        }
        session.get.return_value.json.return_value = {"message": {"items": [
            {**item, "published": {"date-parts": [[2024, 2]]}},
            *[{**item, "DOI": f"10.1234/education-{index}"} for index in range(4)],
            {**item, "DOI": "10.1234/other-education", "container-title": ["Another Journal"]},
        ]}}
        records = list(readings.crossref_articles(session, "math-education", date(2024, 1, 1), date(2024, 3, 1)))
        params = session.get.call_args.kwargs["params"]
        self.assertEqual(params["query.bibliographic"], "mathematics education")
        self.assertEqual(params["filter"], "type:journal-article,from-pub-date:2024-01-01,until-pub-date:2024-03-01")
        self.assertEqual([record["venue"] for record in records],
                         ["Mathematics & Education"] * 3 + ["Another Journal"])
        self.assertEqual(records[0]["venue"], "Mathematics & Education")
        self.assertEqual(records[0]["authors"], "A. Author")

    def test_europe_pmc_limits_search_to_biorxiv(self):
        session = Mock()
        session.get.return_value.json.return_value = {"resultList": {"result": [{
            "doi": "10.1101/2024.02.29.123456",
            "title": "Modeling <i>A. thaliana</i>",
            "firstPublicationDate": "2024-02-29",
        }]}}
        records = list(readings.europe_pmc_articles(session, "systems-biology", date(2024, 1, 1), date(2024, 3, 1)))
        query = session.get.call_args.kwargs["params"]["query"]
        self.assertIn('SRC:PPR AND PUBLISHER:"bioRxiv" AND FIRST_PDATE:[2024-01-01 TO 2024-03-01]', query)
        self.assertIn('TITLE_ABS:"cell migration"', query)
        self.assertEqual(records[0]["title"], "Modeling A. thaliana")

    def test_snapshot_window_limit_and_topic_deduplication(self):
        today = date(2024, 3, 1)
        latest = {"doi": "10.1/latest", "date": "2024-03-01"}
        older = {"doi": "10.1/older", "date": "2023-09-04"}
        lookup = Mock(side_effect=[
            [{"doi": "10.1/stale", "date": "2023-09-03"}, latest, latest, older,
             {"doi": "10.1/overflow", "date": "2024-02-29"}],
            [latest],
        ])
        with patch.dict(readings.SOURCES, {"sample": ("unused", lookup, ("pde", "piml"))}), patch.object(readings, "LIMIT", 2):
            snapshot = readings.fetch_snapshot(None, "sample", today)

        lookup.assert_any_call(None, "pde", date(2023, 9, 4), today)
        self.assertEqual(snapshot, {"refreshed": "2024-03-01", "articles": [
            {**latest, "topics": ["pde", "piml"]},
            {**older, "topics": ["pde"]},
        ]})

    def test_failed_provider_refresh_keeps_previous_snapshot(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "biorxiv-readings.json"
            write_snapshot(path, ["original"])
            with (
                patch.object(readings, "ASSETS", Path(directory)),
                patch.object(readings.argparse.ArgumentParser, "parse_args", return_value=Mock(source="biorxiv")),
                patch.object(readings.requests, "Session") as session,
            ):
                response = session.return_value.__enter__.return_value.get.return_value
                response.raise_for_status.side_effect = requests.HTTPError("Rate limited")
                with self.assertRaisesRegex(requests.HTTPError, "Rate limited"):
                    readings.main()
                response.raise_for_status.side_effect = None
                response.json.return_value = {"resultList": {"result": []}}
                with self.assertRaisesRegex(RuntimeError, "no usable citations"):
                    readings.main()
            self.assertEqual(json.loads(path.read_text()), ["original"])


class SnapshotTest(unittest.TestCase):
    def test_failed_replace_keeps_previous_snapshot(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "feed.json"
            write_snapshot(path, ["original"])
            with patch.object(Path, "replace", side_effect=PermissionError), self.assertRaises(PermissionError):
                write_snapshot(path, ["replacement"])

            self.assertEqual(json.loads(path.read_text()), ["original"])
            self.assertEqual(list(Path(directory).iterdir()), [path])
