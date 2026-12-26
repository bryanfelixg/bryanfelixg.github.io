const arxivSections = {
    last_month: 'articles-list-last-month',
    last_year: 'articles-list-last-year',
    last_5_years: 'articles-list-last-5-years',
    all_time: 'articles-list-all-time',
};

function renderArticle(article, hosts) {
    if (typeof article?.title !== 'string' || !article.title.trim()) {
        throw new Error('Article is missing a title');
    }
    const url = new URL(article.link ?? article.pdf_link);
    if (url.protocol !== 'https:' || !hosts.includes(url.host) || url.username || url.password) {
        throw new Error('Article has an unexpected link');
    }

    const item = document.createElement('li');
    const citation = document.createElement('p');
    citation.className = 'reading-citation';
    const link = document.createElement('a');
    link.href = url.href;
    link.textContent = article.title;
    citation.append(link);

    const metadata = [article.authors, article.year ?? article.posted]
        .filter(value => value && value !== 'N/A');
    if (metadata.length) {
        const details = document.createElement('span');
        details.className = 'entry-meta';
        details.textContent = metadata.join(' \u00b7 ');
        citation.append(details);
    }
    item.append(citation);

    if (article.abstract?.trim() && article.abstract !== 'N/A') {
        const details = document.createElement('details');
        const summary = document.createElement('summary');
        const abstract = document.createElement('p');
        summary.textContent = 'Abstract';
        abstract.textContent = article.abstract;
        details.append(summary, abstract);
        item.append(details);
    }
    return item;
}

function showMessage(list, text) {
    const item = document.createElement('li');
    item.textContent = text;
    list.replaceChildren(item);
}

function showFailure(list, error) {
    console.error(`Could not load ${list.id}:`, error);
    showMessage(list, 'Could not load these articles. Try reloading the page.');
}

async function loadFeed(path, sections, hosts) {
    const lists = Object.entries(sections).map(([range, id]) => [range, document.getElementById(id)]);
    let data;
    try {
        const response = await fetch(path);
        if (!response.ok) {
            throw new Error(`${path}: HTTP ${response.status}`);
        }
        data = await response.json();
    } catch (error) {
        lists.forEach(([, list]) => showFailure(list, error));
        return;
    }

    for (const [range, list] of lists) {
        try {
            const articles = range === 'all' ? data : data?.[range];
            if (!Array.isArray(articles)) {
                throw new Error(`Invalid article list in ${path}`);
            }
            if (articles.length === 0) {
                showMessage(list, 'No matching articles for this period.');
            } else {
                list.replaceChildren(...articles.map(article => renderArticle(article, hosts)));
            }
        } catch (error) {
            showFailure(list, error);
        }
    }
}

async function loadReadings() {
    await Promise.all([
        loadFeed('assets/articles.json', arxivSections, ['arxiv.org', 'www.arxiv.org']),
        loadFeed('assets/biorxiv.json', { all: 'articles-biorxiv' }, ['biorxiv.org', 'www.biorxiv.org', 'doi.org']),
    ]);
    if (window.MathJax?.startup?.promise) {
        await typesetReadings();
    } else {
        document.getElementById('readings-mathjax').addEventListener('load', typesetReadings, { once: true });
    }
}

async function typesetReadings() {
    try {
        await window.MathJax.startup.promise;
        await window.MathJax.typesetPromise([document.querySelector('main')]);
    } catch (error) {
        console.warn('Could not typeset equations in the readings:', error);
    }
}

loadReadings();
