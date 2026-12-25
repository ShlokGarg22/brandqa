import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from brandqa.api import app
from brandqa.revisions import compare_revision_text
from brandqa.store import ReportStore


class RevisionTests(unittest.TestCase):
    def test_plan_and_review_persist_and_identical_revision_cannot_be_confirmed(self):
        step = {'change':'Add serving size to the headline', 'category':'Messaging', 'evidence_ids':['T1']}
        image = {'name':'Original', 'analysis':{'conclusion':{'next_steps':[step]}}}
        with tempfile.TemporaryDirectory() as directory:
            store = ReportStore(Path(directory) / 'workspace.sqlite3')
            original = store.save({'images':[image]}, [('original.jpg',b'original')])
            with patch('brandqa.api.ReportStore', return_value=store):
                client = TestClient(app)
                response = client.put(f'/api/reports/{original}/revision-plan', json={'image_index':0,'step_index':0})
                self.assertEqual(response.status_code, 200, response.text)
                plan = response.json()
                self.assertEqual(store.load(original)[0]['images'][0]['revision_plan']['change'], step['change'])
                missing = client.put(f'/api/reports/{original}/revision-plan', json={'image_index':0,'step_index':1})
                self.assertEqual(missing.status_code, 400)
                for exact, expected in [(['IMAGE1'],400),([],200)]:
                    revised = store.save({'images':[image], 'previous_comparison':{'planned_change':plan,'exact_matches':exact}},
                                         [('revision.jpg',b'revision')])
                    review = client.put(f'/api/reports/{revised}/revision-review', json={'status':'implemented','note':'Checked both images.'})
                    self.assertEqual(review.status_code, expected)
                    if expected == 200:
                        self.assertEqual(store.load(revised)[0]['images'][0]['revision_review']['status'],'implemented')

    def test_text_differences_exclude_low_confidence_and_handle_missing_ocr(self):
        before = {'regions':[{'text':'Serving size','confidence':.92},{'text':'noise','confidence':.2}]}
        after = {'regions':[{'text':'Serving size 36 g','confidence':.96}]}
        self.assertEqual(compare_revision_text(before,after),{'status':'available','added':['serving size 36 g'],'removed':['serving size']})
        self.assertEqual(compare_revision_text(before,{'ocr_error':'failed'})['status'],'unavailable')
