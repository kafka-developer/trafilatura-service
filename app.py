import os
import re
import requests
import trafilatura
from flask import Flask, request, jsonify
from googlenewsdecoder import new_decoderv1

app = Flask(__name__)
API_KEY = os.environ.get('API_KEY', '')

SCRAPE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
}


def authorized():
    if not API_KEY:
        return True
    return request.headers.get('X-API-Key') == API_KEY


def strip_wrapper(html):
    if not html:
        return html
    html = re.sub(r'^\s*<html[^>]*>\s*<body[^>]*>\s*', '', html, flags=re.IGNORECASE)
    html = re.sub(r'\s*</body>\s*</html>\s*$', '', html, flags=re.IGNORECASE)
    return html.strip()


def resolve_url(url):
    """Decode Google News redirect URLs to real article URLs."""
    if 'news.google.com' in url:
        try:
            result = new_decoderv1(url)
            if result.get('status') == True:
                return result['decoded_url']
        except Exception:
            pass
    return url


def fetch_url(url):
    """Fetch with Googlebot UA, following redirects. Returns (final_url, html)."""
    real_url = resolve_url(url)
    try:
        resp = requests.get(real_url, timeout=15, headers=SCRAPE_HEADERS, allow_redirects=True)
        if resp.status_code == 200 and resp.text:
            return resp.url, resp.text
    except Exception:
        pass
    return real_url, None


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
                                'error': 'could not fetch URL', 'resolved_url': real_url})

        text = trafilatura.extract(
            downloaded,
            include_comments=False,
            include_tables=False,
            no_fallback=False,
        )

        # Also try HTML output for richer formatting if plain text is short
        if not text or len(text) < 200:
            html_content = trafilatura.extract(
                downloaded,
                url=real_url or None,
                include_formatting=True,
                include_links=False,
                output_format='html',
                favor_precision=True,
                no_fallback=False,
            )
            html_content = strip_wrapper(html_content or '')
            if html_content:
                return jsonify({'ok': True, 'content': html_content, 'title': ''})

        if not text:
            return jsonify({'ok': False, 'content': '', 'title': '',
                            'error': 'no content extracted', 'resolved_url': real_url})

        # Wrap plain text paragraphs in <p> tags for WordPress
        paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
        content = '\n'.join('<p>' + p.replace('\n', ' ') + '</p>' for p in paragraphs)

        title = ''
        if not html_input:
            meta = trafilatura.extract_metadata(downloaded)
            title = (meta.title or '') if meta else ''

        return jsonify({'ok': True, 'content': content, 'title': title})

    except Exception as e:
        return jsonify({'ok': False, 'content': '', 'title': '', 'error': str(e)}), 500


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
