# Personal academic site

This is a static GitHub Pages site. To preview it locally, run `python -m http.server 8000` at the repository root and open `http://localhost:8000/`. The readings page needs HTTP rather than `file://` to load its saved JSON.

The home, publications, and readings pages share `css/homestyle.css` for the blue-and-gray palette, typography, and responsive layout. Their masthead navigation is written in each HTML page so it works without JavaScript.

## Publishing and scheduled readings

In the GitHub repository, set **Settings → Pages → Build and deployment → Source** to **GitHub Actions**. Pushes to `main` publish the site. The **Refresh and publish site** workflow also attempts a daily feed refresh and can be run manually from the Actions tab on `main`. The refresh commits changed snapshots to `main` using the workflow's built-in token; repository rules must permit that write. It publishes the same snapshots directly to Pages without requiring a personal access token.

arXiv is searched directly. bioRxiv preprints are discovered through the Europe PMC index: results are restricted to bioRxiv by publisher, not by the categories from bioRxiv's former search page. The results are snapshots, not live searches. If a provider fails, the workflow keeps that provider's previous snapshot, still publishes any valid updates, and reports the refresh failure in Actions.

To test the feed scripts with Python 3.12:

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r python/requirements.txt
python -m unittest discover -s python
```

Run `python python/arxiv_script.py` or `python python/biorxiv_script.py` to refresh one snapshot locally.
