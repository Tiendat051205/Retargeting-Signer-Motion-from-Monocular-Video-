"""Local Flask server: text -> dictionary gloss/clip plan -> browser player."""
import argparse
from pathlib import Path
from flask import Flask, jsonify, render_template, request, url_for
from werkzeug.exceptions import RequestEntityTooLarge
from services.sign_mapper import SignMapper
from services.text_processor import MAX_TEXT_LENGTH, normalize_text

BASE_DIR = Path(__file__).resolve().parent


def create_app(config=None):
    # Flask serves this folder locally; Vercel serves the same URL from public/.
    app = Flask(__name__, static_folder='public/static', static_url_path='/static')
    app.config.from_mapping(
        MAX_CONTENT_LENGTH=16_384,
        SIGN_DICTIONARY=BASE_DIR/'data'/'signs.json',
    )
    if config:
        app.config.update(config)
    app.json.ensure_ascii = False
    mapper = SignMapper(app.config['SIGN_DICTIONARY'])
    app.extensions['sign_mapper'] = mapper

    @app.get('/')
    def index():
        return render_template('index.html',
            app_config={
                'catalogUrl': url_for('catalog'),
                'translateUrl': url_for('translate'),
                'modelUrl': url_for('static', filename='models/SignAvatar_5Signs.glb'),
            },
            import_map={'imports': {
                'three': url_for('static', filename='vendor/three/build/three.module.js'),
                'three/addons/': url_for('static', filename='vendor/three/examples/jsm/'),
            }})

    @app.get('/api/signs')
    def catalog():
        return jsonify(signs=mapper.signs, count=len(mapper.signs))

    @app.get('/api/health')
    def health():
        return jsonify(status='ok', sign_count=len(mapper.signs))

    @app.post('/api/translate')
    def translate():
        payload = request.get_json(silent=True) if request.is_json else None
        if not isinstance(payload, dict) or not isinstance(payload.get('text'), str):
            return jsonify(status='error', message='Vui lòng gửi trường text dạng chuỗi trong JSON.'), 400
        text = payload['text']
        if len(text) > MAX_TEXT_LENGTH:
            return jsonify(status='error', message=f'Nhập tối đa {MAX_TEXT_LENGTH} ký tự.'), 400
        if not normalize_text(text):
            return jsonify(status='error', message='Bạn chưa nhập từ hoặc cụm từ.'), 400
        result = mapper.translate(text)
        if not result['playable']:
            result['message'] = ('Thư viện hiện chưa có mục cho: ' + ', '.join(result['unknown'])
                                 if result['unknown'] else 'Hãy nhập một từ hoặc cụm từ trong thư viện.')
            return jsonify(result), 422
        return jsonify(result)

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(_error):
        return jsonify(status='error', message='Nội dung quá dài. Nhập tối đa 500 ký tự.'), 413

    return app


app = create_app()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Run the local text-to-sign prototype.')
    parser.add_argument('--port', type=int, default=5055)
    args = parser.parse_args()
    app.run(host='127.0.0.1', port=args.port, debug=False)
