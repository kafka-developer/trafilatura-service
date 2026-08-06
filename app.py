import os
import re
import trafilatura
from flask import Flask, request, jsonify

app = Flask(__name__)
API_KEY = os.environ.get('API_KEY', '')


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
        # Prefer stored HTML so we don't re-fetch (many news sites block bots).
        # Fall back to fetching the URL only when no HTML is provided.
        if html_input:
            downloaded = html_input
        else:
            downloaded = trafilatura.fetch_url(url)
            if not downloaded:
                return jsonify({'ok': False, 'content': '', 'title': '',
                                'error': 'could not fetch URL'})

        content = trafilatura.extract(
            downloaded,
            url=url or None,
            include_formatting=True,
            include_links=False,
            output_format='html',
            favor_precision=True,
            no_fallback=False,
        )

        content = strip_wrapper(content or '')

        # Title: only meaningful when we fetched the URL ourselves.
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
