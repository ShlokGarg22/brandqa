import unittest
import tempfile
import json
import uuid
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from brandqa.api import app
from brandqa.quality import metrics, get_run


class QualityTests(unittest.TestCase):
    def test_unavailable_is_neither_success_nor_miss(self):
        rows = [{'expected':'contradicted','review':'contradicted','flagged':True},
                {'expected':'contradicted','review':'supported','flagged':False},
                {'expected':'contradicted','review':'unavailable','flagged':True},
                {'expected':'supported','review':'uncertain','flagged':True},
                {'expected':'supported','review':'supported','flagged':False}]
        self.assertEqual(metrics(rows), {'total':5,'incorrect_total':3,'incorrect_flagged':1,'incorrect_missed':1,
                                        'supported_total':2,'supported_flagged':1,'unavailable':1})

    def test_run_path_must_be_uuid(self):
        with self.assertRaises(KeyError): get_run('../reports.sqlite3')

    def test_quality_endpoints_and_saved_history(self):
        with tempfile.TemporaryDirectory() as directory, patch('brandqa.quality.RUNS', Path(directory)):
            run_id = str(uuid.uuid4())
            payload = {'id':run_id,'created_at':'2026-01-01T00:00:00Z','repetitions':[]}
            (Path(directory)/(run_id+'.json')).write_text(json.dumps(payload),encoding='utf-8')
            client=TestClient(app)
            self.assertEqual(client.get('/api/quality/runs').json()[0]['id'],run_id)
            self.assertEqual(client.get('/api/quality/runs/'+run_id).json()['id'],run_id)
            self.assertEqual(client.post('/api/quality/run', data={'repeats':4}).status_code,400)
