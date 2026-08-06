import os
import re
import requests
import trafilatura
from flask import Flask, request, jsonify

app = Flask(__name__)
API_KEY = os.environ.get('API_KEY', '')

BROWSER_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/120.0.0.0 Safari/537.36'
    ),
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.5',
    'Accept-Encoding': 'gzip, deflate, br',
    'DNT': '1',
    'Connection': 'keep-alive',
    'Upgrade-Insecure-Requests': '1',
}


def authorized():
    if not API_KEY:
        return True
    return request.headers.get('X-API-Key') == API_KEY


def strip_wrapper(html):
    """Remove the <html><body> wrapper Trafilatura adds to html output."""
    if not html:
        return html
    html = re.sub(r'^\s*<html[^>]*>\s*<body[^>]*>\s*', '', html, flags=re.IGNORECASE)
    html = re.sub(r'\s*</body>\s*</html>\s*$', '', html, flags=re.IGNORECASE)
    return html.strip()


def resolve_gnews(url):
    """Convert Google News RSS article URL to the canonical articles URL.
    /rss/articles/CBMi... serves the Google News page; /articles/CBMi... redirects."""
    return re.sub(r'news\.google\.com/rss/articles/', 'news.google.com/articles/', url)


def fetch_url(url):
    """Fetch URL with browser headers, following redirects."""
    # Google News RSS URLs need the /rss/ prefix stripped to get the HTTP redirect.
    fetch_url_str = resolve_gnews(url)
    try:
        session = requests.Session()
        r = session.get(fetch_url_str, headers=BROWSER_HEADERS,
                        allow_redirects=True, timeout=20)
        if r.status_code == 200 and r.text:
            return r.url, r.text
    except Exception:
        pass
    # Fallback to trafilatura's own fetcher with the original URL
    downloaded = trafilatura.fetch_url(url)
    return url, downloaded


@app.route('/health')
def health():
    return jsonify({'ok': True})


@app.route('/extract', methods=['POST'])
def extract():
    if not authorized():
        return jsonify({'error': 'unauthorized'}), 401

    data = request.get_json(silent=True) or {}
    url        = (data.get('url')  or '').strip()
    html_input = (data.get('html') or '').strip()

    if not url and not html_input:
        return jsonify({'error': 'url or html required'}), 400

    try:
        if html_input:
            downloaded = html_input
            real_url   = url
        else:
            real_url, downloaded = fetch_url(url)
            if not downloaded:
                return jsonify({'ok': False, 'content': '', 'title': '',
                                'error': 'could not fetch URL'})

        content = trafilatura.extract(
            downloaded,
            url=real_url or None,
            include_formatting=True,
            include_links=False,
            output_format='html',
            favor_precision=True,
            no_fallback=False,
        )

        content = strip_wrapper(content or '')

        title = ''
        if not html_input:
            meta = trafilatura.extract_metadata(downloaded)
            title = (meta.title or '') if meta else ''

        return jsonify({
            'ok':      bool(content),
            'content': content,
            'title':   title,
        })

    except Exception as e:
        return jsonify({'ok': False, 'content': '', 'title': '', 'error': str(e)}), 500


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
