const sources = {
    arxiv: 'arxiv-readings.json',
    biorxiv: 'biorxiv-readings.json',
    journals: 'journal-readings.json',
};
const filters = document.getElementById('reading-filters');
const topic = document.getElementById('reading-topic');
const source = document.getElementById('reading-source');
const period = document.getElementById('reading-period');
const search = document.getElementById('reading-search');
const status = document.getElementById('reading-status');
const results = document.getElementById('reading-results');
const mathScript = document.getElementById('readings-mathjax');
const more = document.getElementById('reading-more');
const topicLabels = new Map(Array.from(topic.options, option => [option.value, option.textContent]));
const pageSize = 10;
const dateFormat = new Intl.DateTimeFormat('en', {dateStyle: 'medium', timeZone: 'UTC'});
let articles = [];
let matches = [];
let unsuccessful = 0;
let mathQueue = Promise.resolve();

function typesetTitles(items) {
    const ready = window.MathJax?.startup?.promise;
    if (!ready) return;
    mathQueue = mathQueue.then(() => ready).then(() => {
        const titles = items.filter(item => item.isConnected).map(item => item.querySelector('a'));
        if (titles.length) return window.MathJax.typesetPromise(titles);
    }).catch(error => console.warn('Could not typeset reading titles:', error));
}

function renderArticle(article) {
    const item = document.createElement('li');
    const citation = document.createElement('p');
    citation.className = 'reading-citation';
    const link = document.createElement('a');
    link.href = article.link;
    link.textContent = article.title;

    const authors = document.createElement('span');
    authors.className = 'entry-meta';
    authors.textContent = article.authors;

    const metadata = document.createElement('span');
    metadata.className = 'entry-meta';
    const date = document.createElement('time');
    date.dateTime = article.date;
    date.textContent = dateFormat.format(new Date(article.date));
    metadata.append(`${article.venue} \u00b7 `, date);
    const topics = document.createElement('span');
    topics.className = 'entry-meta';
    topics.textContent = article.topics.map(id => topicLabels.get(id)).join(' \u00b7 ');

    citation.append(link);
    if (article.authors) citation.append(authors);
    citation.append(metadata, topics);
    item.append(citation);
    return item;
}

function showNextPage(moveFocus = false) {
    const offset = results.children.length;
    const items = matches.slice(offset, offset + pageSize).map(renderArticle);
    results.append(...items);
    typesetTitles(items);
    const shown = results.children.length;
    more.hidden = shown >= matches.length;
    const count = matches.length ? `Showing ${shown} of ${matches.length} articles.` : 'No articles match these filters.';
    status.textContent = `${count}${unsuccessful ? ' Some saved sources could not be loaded.' : ''}`;
    if (moveFocus) items[0]?.querySelector('a').focus();
}

function filterArticles() {
    const start = new Date();
    start.setUTCDate(start.getUTCDate() - Number(period.value) + 1);
    const cutoff = start.toISOString().slice(0, 10);
    const terms = search.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    matches = articles.filter(article => {
        if (source.value && !article.sources.includes(source.value)) return false;
        if (topic.value && !article.topics.includes(topic.value)) return false;
        if (period.value && article.date < cutoff) return false;
        const text = `${article.title} ${article.authors} ${article.venue}`.toLowerCase();
        return terms.every(term => text.includes(term));
    }).sort((a, b) => b.date.localeCompare(a.date) || a.title.localeCompare(b.title));
    window.MathJax?.typesetClear?.([results]);
    results.replaceChildren();
    showNextPage();
}

function validDate(value) {
    return /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(Date.parse(value));
}

async function loadSource(id, file) {
    const freshness = document.getElementById(`${id}-status`);
    try {
        const response = await fetch(`assets/${file}`);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const snapshot = await response.json();
        if (!validDate(snapshot?.refreshed) || !Array.isArray(snapshot.articles) || !snapshot.articles.length) {
            throw new Error('Invalid snapshot');
        }
        const saved = snapshot.articles.map(article => {
            const url = new URL(article.link);
            if (url.origin !== 'https://doi.org' || url.username || url.password ||
                decodeURIComponent(url.pathname) !== `/${article.doi}` ||
                typeof article.doi !== 'string' || !article.doi.startsWith('10.') ||
                typeof article.title !== 'string' || !article.title.trim() ||
                typeof article.authors !== 'string' || typeof article.venue !== 'string' ||
                !validDate(article.date) || !Array.isArray(article.topics) || !article.topics.length ||
                !article.topics.every(key => key && topicLabels.has(key))) {
                throw new Error('Invalid citation');
            }
            return {...article, sources: [id]};
        });
        const refreshed = dateFormat.format(new Date(snapshot.refreshed));
        freshness.textContent = `Last refreshed ${refreshed}`;
        return saved;
    } catch (error) {
        console.error(`Could not load readings from ${id}:`, error);
        freshness.textContent = 'Saved list unavailable';
        unsuccessful++;
        return [];
    }
}

async function loadReadings() {
    status.textContent = 'Loading the saved reading list\u2026';
    const feeds = await Promise.all(Object.entries(sources).map(([id, file]) => loadSource(id, file)));
    const combined = new Map();
    for (const article of feeds.flat()) {
        const existing = combined.get(article.doi);
        if (existing) {
            existing.topics = [...new Set([...existing.topics, ...article.topics])];
            existing.sources.push(...article.sources);
        } else {
            combined.set(article.doi, article);
        }
    }
    articles = [...combined.values()];
    if (!articles.length) {
        status.textContent = 'The saved reading list could not be loaded. Try reloading the page or visit a source directly.';
        return;
    }
    filters.hidden = false;
    mathScript.addEventListener('load', () => typesetTitles([...results.children]), {once: true});
    filters.addEventListener('input', filterArticles);
    more.addEventListener('click', () => showNextPage(true));
    filterArticles();
}

loadReadings();
