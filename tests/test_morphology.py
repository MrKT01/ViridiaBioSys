import io
import base64
import os
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image, ImageDraw
from morphology import MorphologyStore, extract_features, MorphologyError
import viridia_api as api


def sample_image(color=(40, 150, 55)):
    im = Image.new('RGB', (180, 120), (245, 245, 245))
    d = ImageDraw.Draw(im)
    d.ellipse((35, 10, 145, 110), fill=color)
    b = io.BytesIO(); im.save(b, format='PNG'); return b.getvalue()


class MorphologyTests(unittest.TestCase):
    def test_extracts_bounded_visual_descriptors(self):
        result = extract_features(sample_image(), 'leaf')
        self.assertEqual(result['organ'], 'leaf')
        self.assertGreater(result['features']['green_pixel_ratio'], 0)
        self.assertIn('edge_density', result['features'])
        self.assertTrue(result['notes'])

    def test_rejects_invalid_image_and_organ(self):
        with self.assertRaises(MorphologyError): extract_features(b'not image')
        with self.assertRaises(MorphologyError): extract_features(sample_image(), 'wing')

    def test_library_persists_and_classifier_compares_examples(self):
        with tempfile.TemporaryDirectory() as td:
            store = MorphologyStore(os.path.join(td, 'morphology.json'), os.path.join(td, 'images'))
            item = store.add_sample('Aloe vera', sample_image(), 'leaf', 'foto de referencia')
            self.assertEqual(item['species'], 'Aloe vera')
            self.assertTrue(store.image_path(item['id']))
            query = extract_features(sample_image(), 'leaf')['features']
            matches = store.classify(query, 'leaf')
            self.assertEqual(matches[0]['species'], 'Aloe vera')
            restored = MorphologyStore(os.path.join(td, 'morphology.json'), os.path.join(td, 'images'))
            self.assertEqual(len(restored.list_samples()), 1)

    def test_association_combines_local_match_and_wikipedia_research(self):
        with tempfile.TemporaryDirectory() as td:
            store = MorphologyStore(os.path.join(td, 'm.json'), os.path.join(td, 'images'))
            item = store.add_sample('Aloe vera', sample_image(), 'leaf')
            analyzed = store.analyze(sample_image(), 'leaf')
            api.set_services(morph=store, runner=object(), sem=object(), fb=object(), store=object())
            class FakeCore:
                def research(self, name, refresh=False, save=False):
                    return {'status':'complete','canonical_name':name,'claims':[{'provider':'wikipedia','field':'description','value':'Planta suculenta.','url':'https://es.wikipedia.org/wiki/Aloe_vera'},{'provider':'gbif','field':'canonical_name','value':name}]}
            try:
                with patch.object(api, 'get_core', return_value=FakeCore()):
                    result=api._morph_associate({'analysis_id':analyzed['id']})
                self.assertEqual(result['candidates'][0]['candidate'], 'Aloe vera')
                self.assertIn('Wikipedia', result['method'])
                self.assertIn('Planta suculenta', result['candidates'][0]['wikipedia'])
            finally:
                api.set_services()

    def test_user_correction_becomes_reusable_labeled_example(self):
        with tempfile.TemporaryDirectory() as td:
            store = MorphologyStore(os.path.join(td, 'm.json'), os.path.join(td, 'images'))
            analyzed = store.analyze(sample_image(), 'leaf')
            result = store.correct_analysis(analyzed['id'], 'Mentha spicata', 'confundí la hoja')
            self.assertEqual(result['sample']['species'], 'Mentha spicata')
            self.assertEqual(result['feedback_count'], 1)
            matches = store.classify(analyzed['features'], 'leaf')
            self.assertEqual(matches[0]['species'], 'Mentha spicata')
            restored = MorphologyStore(os.path.join(td, 'm.json'), os.path.join(td, 'images'))
            self.assertEqual(restored.list_samples()[0]['species'], 'Mentha spicata')

    def test_api_upload_and_analysis_share_library(self):
        with tempfile.TemporaryDirectory() as td:
            store = MorphologyStore(os.path.join(td, 'm.json'), os.path.join(td, 'images'))
            api.set_services(morph=store, runner=object(), sem=object(), fb=object(), store=object())
            data_url = 'data:image/png;base64,' + base64.b64encode(sample_image()).decode()
            try:
                saved = api._morph_upload({'species': 'Aloe vera', 'data_url': data_url, 'organ': 'leaf'})
                analyzed = api._morph_analyze({'data_url': data_url, 'organ': 'leaf'})
                self.assertTrue(saved['ok'])
                self.assertEqual(analyzed['matches'][0]['species'], 'Aloe vera')
            finally:
                api.set_services()

if __name__ == '__main__': unittest.main()
