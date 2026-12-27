# Personal academic site

This is a static GitHub Pages site. To preview it locally, run `python -m http.server 8000` at the repository root and open `http://localhost:8000/`. The readings page needs HTTP rather than `file://` to load its saved JSON.

The home, publications, and readings pages share `css/homestyle.css` for the blue-and-gray palette, typography, and responsive layout. Their masthead navigation is written in each HTML page so it works without JavaScript.

## Publishing and scheduled readings

In the GitHub repository, set **Settings → Pages → Build and deployment → Source** to **GitHub Actions**. Pushes to `main` publish the site. The **Refresh and publish site** workflow also attempts a daily feed refresh and can be run manually from the Actions tab on `main`. The refresh commits changed snapshots to `main` using the workflow's built-in token; repository rules must permit that write. It publishes the same snapshots directly to Pages without requiring a personal access token.

The readings page combines three saved snapshots: arXiv through DataCite's DOI index, bioRxiv through Europe PMC for systems biology, and journal articles through Crossref. Results cover a rolling 180 days at refresh time, with up to eight matches per topic and source. DataCite matches title and description phrases, Europe PMC matches titles and abstracts, and Crossref ranks bibliographic searches by relevance. Crossref matches need a full publication date, and each journal can contribute up to three results per topic. The page merges identical DOIs, sorts by date, and lets readers filter by topic, source or date, and search by title, author, or journal. Preprints and journal versions with different DOIs are not merged. These are open metadata indexes, not a guarantee of free full text.

The results are dated snapshots, not live searches. If a refresh fails, Actions logs the error and annotates the run with a warning, retains the previous snapshot for that source, and publishes any successful updates. Failures in testing, committing snapshots, or publishing still fail the workflow.

To test the feed scripts with Python 3.12:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r python/requirements.txt
python -m unittest discover -s python
```

Run `python python/refresh_readings.py arxiv`, `python python/refresh_readings.py biorxiv`, or `python python/refresh_readings.py journals` to refresh one snapshot locally.
