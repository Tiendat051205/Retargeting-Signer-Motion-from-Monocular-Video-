import json
from pathlib import Path
import struct
import tempfile
import unittest
import unicodedata

from app import BASE_DIR, create_app
from services.sign_mapper import SignMapper


class TranslationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app({'TESTING': True})
        cls.client = cls.app.test_client()

    def translate(self, text):
        return self.client.post('/api/translate', json={'text': text})

    def test_all_five_signs_match_the_exported_clip_names(self):
        expected = {'cái bát': 'SIGN_CAI_BAT', 'điện thoại': 'SIGN_DIEN_THOAI',
                    'áo': 'SIGN_AO', 'đứng': 'SIGN_DUNG', 'con bò': 'SIGN_CON_BO'}
        for text, clip in expected.items():
            with self.subTest(text=text):
                response = self.translate(text)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.json['playable'])
                self.assertEqual(response.json['sequence'][0]['clip'], clip)

    def test_unicode_case_and_whitespace_normalization(self):
        text = unicodedata.normalize('NFD', '  ĐIỆN   THOẠI\n')
        result = self.translate(text).json
        self.assertEqual(result['normalized_text'], 'điện thoại')
        self.assertEqual(result['sequence'][0]['gloss'], 'DIEN_THOAI')

    def test_sequence_preserves_order_and_repetitions(self):
        response = self.translate('áo; cái bát, áo. đứng! con bò')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([s['gloss'] for s in response.json['sequence']],
                         ['AO', 'CAI_BAT', 'AO', 'DUNG', 'CON_BO'])

    def test_unknown_content_blocks_playback_instead_of_being_dropped(self):
        response = self.translate('tôi dùng điện thoại màu đỏ')
        self.assertEqual(response.status_code, 422)
        self.assertFalse(response.json['playable'])
        self.assertEqual(response.json['unknown'], ['tôi dùng', 'màu đỏ'])
        self.assertEqual(response.json['sequence'][0]['gloss'], 'DIEN_THOAI')

    def test_no_unverified_synonym_or_accent_removal(self):
        for text in ('bát', 'ao', 'bo', 'dog'):
            with self.subTest(text=text):
                self.assertEqual(self.translate(text).status_code, 422)

    def test_phrase_must_not_cross_a_punctuation_boundary(self):
        response = self.translate('điện, thoại')
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json['sequence'], [])
        self.assertEqual(response.json['unknown'], ['điện', 'thoại'])

    def test_longest_phrase_wins_when_dictionary_expands(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'signs.json'
            path.write_text(json.dumps([
                {'input':'áo', 'gloss':'AO', 'clip':'SIGN_AO'},
                {'input':'áo khoác', 'gloss':'AO_KHOAC', 'clip':'SIGN_AO_KHOAC'},
            ]),encoding='utf-8')
            self.assertEqual(SignMapper(path).translate('áo khoác áo')['sequence'], [
                {'input':'áo khoác','gloss':'AO_KHOAC','clip':'SIGN_AO_KHOAC','review_status':'draft'},
                {'input':'áo','gloss':'AO','clip':'SIGN_AO','review_status':'draft'},
            ])

    def test_invalid_or_empty_payload(self):
        for payload in ([], None, {}, {'text': 12}, {'text': ''}, {'text': '  '}):
            with self.subTest(payload=payload):
                response = self.client.post('/api/translate', json=payload)
                self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.post('/api/translate', data='{bad',content_type='application/json').status_code,400)

    def test_length_limits_and_punctuation_only_input(self):
        self.assertEqual(self.translate('áo '*200).status_code,400)
        self.assertEqual(self.translate(', ; .').status_code,422)
        self.assertEqual(self.translate('x'*20_000).status_code,413)

    def test_glb_and_dictionary_share_a_clip_contract(self):
        raw = (BASE_DIR/'public/static/models/SignAvatar_5Signs.glb').read_bytes()
        magic, version, size = struct.unpack_from('<III',raw)
        self.assertEqual((magic,version,size),(0x46546C67,2,len(raw)))
        json_size, _ = struct.unpack_from('<II',raw,12)
        asset = json.loads(raw[20:20+json_size])
        clips = {a['name'] for a in asset['animations']}
        signs = self.client.get('/api/signs').json['signs']
        self.assertEqual(clips,{s['clip'] for s in signs})
        self.assertEqual(len(clips),5)

    def test_page_catalog_and_local_assets_are_served(self):
        self.assertEqual(self.client.get('/').status_code,200)
        self.assertEqual(self.client.get('/api/health').json,{'status':'ok','sign_count':5})
        for filename in ['models/SignAvatar_5Signs.glb','js/avatar.js','js/player.js',
                         'vendor/three/build/three.core.js',
                         'vendor/three/examples/jsm/utils/SkeletonUtils.js']:
            with self.subTest(filename=filename):
                response = self.client.get('/static/'+filename)
                self.assertEqual(response.status_code,200)
                response.close()


if __name__ == '__main__':
    unittest.main()
