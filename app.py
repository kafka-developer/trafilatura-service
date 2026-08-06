import os
import trafilatura
from flask import Flask, request, jsonify

app = Flask(__name__)
API_KEY = os.environ.get('API_KEY', '')


def authorized():
    if not API_KEY:
        return True  # no key set = dev/open mode
    return request.headers.get('X-API-Key') == API_KEY


@app.route('/health')
def health():
    return jsonify({'ok': True})


@app.route('/extract', methods=['POST'])
def extract():
    if not authorized():
        return jsonify({'error': 'unauthorized'}), 401

    data = request.get_json(silent=True) or {}
    url = (data.get('url') or '').strip()

    if not url:
        return jsonify({'error': 'url required'}), 400

    try:
        downloaded = trafilatura.fetch_url(url)
        if not downloaded:
            return jsonify({'ok': False, 'content': '', 'title': '', 'error': 'could not fetch URL'})

        content = trafilatura.extract(
            downloaded,
            include_formatting=True,
            include_links=False,
            output_format='html',
            favor_precision=True,
            no_fallback=False,
        )

        meta = trafilatura.extract_metadata(downloaded)
        title = (meta.title or '') if meta else ''

        return jsonify({
            'ok': bool(content),
            'content': content or '',
            'title': title,
        })

    except Exception as e:
        return jsonify({'ok': False, 'content': '', 'title': '', 'error': str(e)}), 500


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
