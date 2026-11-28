import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.fleet import create_app
from backend.protection_monitor import Monitor, protection_events


class ProtectionMonitorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir='backend/tests')
        self.root = Path(self.tmp.name)
        self.app = create_app(self.root / 'database', worker=False)
        tenant = self.app.state.engine.create_company('Test', 'admin', 'fixture-password')
        _, self.key = self.app.state.engine.enroll(tenant, 'test-host', 'Windows')
        self.client = TestClient(self.app)
        self.client.post('/api/login', headers={'X-Network-Knight':'dashboard'}, json={'username':'admin','password':'fixture-password'})
        self.monitor = Monitor(self.root / 'state.json')
        self.headers = {'Authorization': 'Bearer ' + self.key}

    def tearDown(self):
        self.client.close()
        self.app.state.engine.close()
        self.tmp.cleanup()

    def state(self):
        return dict(events=self.client.get('/api/events').json()['events'], alerts=self.client.get('/api/alerts').json()['alerts'])

    def transport(self, url, key, path, body):
        response = self.client.post('/api/agent/events', json=body, headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def flush(self):
        with patch('backend.protection_monitor.post', side_effect=self.transport):
            return self.monitor.flush('http://127.0.0.1:8787', self.key)

    def test_off_initial_and_transition_alerts_without_poll_flood(self):
        self.monitor.poll(lambda: ({'defender': False, 'firewall:Public': False}, []))
        count = len(self.monitor.state['pending'])
        self.monitor.poll(lambda: ({'defender': False, 'firewall:Public': False}, []))
        self.assertEqual(len(self.monitor.state['pending']), count)
        self.monitor.poll(lambda: ({'defender': True, 'firewall:Public': True}, []))
        self.monitor.poll(lambda: ({'defender': False, 'firewall:Public': True}, []))
        self.flush()
        state = self.state()
        self.assertEqual([a['ruleId'] for a in state['alerts']].count('WIN-010'), 2)
        self.assertEqual([a['ruleId'] for a in state['alerts']].count('WIN-011'), 1)
        self.assertIn('protection_restored', {e['action'] for e in state['events']})
        self.assertTrue(all(e['origin'] == 'collector' for e in state['events']))

    def test_unknown_status_does_not_create_false_off_alert(self):
        self.assertEqual(protection_events({}, {'defender': None}), [])
        self.assertIn('Access denied', self.monitor.poll(lambda: ({}, ['Access denied'])))
        self.flush()
        self.assertEqual(self.state()['alerts'], [])
        self.assertEqual(self.monitor.checks, {})

    def test_restart_and_lost_ack_retries_keep_ids_and_deduplicate(self):
        self.monitor.poll(lambda: ({'defender': False}, []))
        pending = self.monitor.state['pending']
        self.client.post('/api/agent/events', json={'events': pending}, headers=self.headers)
        self.monitor = Monitor(self.root / 'state.json')
        self.assertEqual(self.monitor.state['pending'], pending)
        self.assertEqual(self.flush(), 0)
        self.assertEqual(len(self.state()['alerts']), 1)
        self.assertEqual(json.loads((self.root / 'state.json').read_text())['pending'], [])

    def test_protection_heartbeat_reports_booleans_and_clears_failed_checks(self):
        body = dict(backlog=0, error='', checks={'defender': True, 'firewall:Public': False})
        self.assertEqual(self.client.post('/api/agent/heartbeat', json=body, headers=self.headers).status_code, 200)
        state = self.state()
        self.assertEqual(self.client.get('/api/devices').json()[0]['checks'], body['checks'])
        body['checks'] = {'defender': 'false'}
        self.assertEqual(self.client.post('/api/agent/heartbeat', json=body, headers=self.headers).status_code, 400)
        body['checks'] = {}
        self.client.post('/api/agent/heartbeat', json=body, headers=self.headers)
        self.assertEqual(self.client.get('/api/devices').json()[0]['checks'], {})



if __name__ == '__main__':
    unittest.main()
