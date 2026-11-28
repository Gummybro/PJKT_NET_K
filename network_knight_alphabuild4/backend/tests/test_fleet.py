"""Isolated test fixtures only. Never writes to the live monitoring database."""
import json
import io
import tempfile
import unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.fleet import create_app
from backend.fleet_core import Engine,stamp
from backend.fleet_ai import cycle,validate_rule,rule_test,train_baseline,evaluate_model,deliver_email,ollama
from backend.normalization import normalize
from agent.knight_agent import Agent,linux_event,validate_url

H={'X-Network-Knight':'dashboard'}
PASSWORD='isolated-test-password'


class FleetTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.app=create_app(self.tmp.name,worker=False)
        self.e=self.app.state.engine;self.db=self.e.db
        self.tenant=self.e.create_company('Lab A','admin-a',PASSWORD,True)
        self.other=self.e.create_company('Lab B','admin-b',PASSWORD)
        self.client=TestClient(self.app)
        self.login('admin-a')
        self.did,self.key=self.e.enroll(self.tenant,'Test Windows','Windows')
        self.did2,self.key2=self.e.enroll(self.other,'Other Windows','Windows')

    def tearDown(self):
        self.client.close();self.e.close();self.tmp.cleanup()

    def login(self,name):
        r=self.client.post('/api/login',headers=H,json=dict(username=name,password=PASSWORD));self.assertEqual(r.status_code,200)

    def post(self,path,data):return self.client.post('/api'+path,headers=H,json=data)

    def event(self,i=1,action='defender_disabled',**kwargs):
        return dict(timestamp=stamp(),source='test-only',action=action,message='Isolated unittest fixture',severity='high',external_id=str(i),host='untrusted hostname',**kwargs)

    def send(self,events,key=None):return self.client.post('/api/agent/events',headers={'Authorization':'Bearer '+(key or self.key)},json={'events':events})

    def test_real_data_only_and_authorization(self):
        self.assertEqual(self.client.get('/api/events').json()['total'],0)
        self.assertEqual(self.client.get('/api/alerts').json()['total'],0)
        self.assertEqual(self.send([self.event()],key='invalid').status_code,401)
        self.assertEqual(self.client.post('/api/devices',json={'name':'x','os':'Windows'}).status_code,403)
        self.assertEqual(self.client.post('/api/devices',headers={**H,'Origin':'https://evil.example'},json={}).status_code,403)
        self.assertEqual(self.client.get('/api/me',headers={'Host':'evil.example'}).status_code,403)

    def test_isolation_identity_dedup_evidence(self):
        self.assertEqual(self.send([self.event()]).json()['accepted'],1)
        self.assertEqual(self.send([self.event()]).json()['duplicates'],1)
        self.assertEqual(self.send([self.event()],self.key2).json()['accepted'],1)
        rows=self.client.get('/api/events').json()['events']
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['host'],'Test Windows');self.assertEqual(rows[0]['tenant'],self.tenant)
        alert=self.client.get('/api/alerts').json()['alerts'][0]
        self.assertEqual(len(self.client.get('/api/alerts/'+str(alert['id'])).json()['evidence']),1)
        self.login('admin-b')
        self.assertEqual(self.client.get('/api/alerts/'+str(alert['id'])).status_code,404)
        self.assertEqual(self.client.patch('/api/devices/'+self.did,headers=H,json={'enabled':False}).status_code,404)
        self.assertEqual(self.client.get('/api/events?device='+self.did).json()['total'],0)
        self.assertEqual(self.client.get('/api/export?device='+self.did).json()['events'],[])

    def test_roles_and_revocation(self):
        self.assertEqual(self.post('/users',dict(username='viewer',password=PASSWORD,role='viewer')).status_code,200)
        self.login('viewer')
        self.assertEqual(self.post('/devices',dict(name='denied',os='Linux')).status_code,403)
        self.assertEqual(self.client.get('/api/policy').status_code,403)
        self.assertEqual(self.client.get('/api/export').status_code,403)
        self.assertEqual(self.client.patch('/api/alerts/1',headers=H,json={'status':'resolved'}).status_code,403)
        self.login('admin-a')
        self.assertEqual(self.post('/devices/'+self.did+'/rotate',{}).status_code,200)
        self.assertEqual(self.send([self.event()]).status_code,401)

    def test_session_reset_preserves_history(self):
        self.send([self.event()])
        self.post('/log-sessions',{'token':'one-tab'})
        self.send([self.event(2)])
        self.assertEqual(self.client.get('/api/events?session=one-tab').json()['total'],1)
        self.assertEqual(self.post('/log-sessions/one-tab/reset',{}).json()['deleted'],0)
        self.assertEqual(self.client.get('/api/events?session=one-tab').json()['total'],0)
        self.assertEqual(self.client.get('/api/events').json()['total'],2)
        self.login('admin-b');self.assertEqual(self.client.get('/api/events?session=one-tab').status_code,400)

    def test_alert_workflow_assignment(self):
        self.send([self.event()]);aid=self.client.get('/api/alerts').json()['alerts'][0]['id']
        r=self.client.patch('/api/alerts/'+str(aid),headers=H,json={'status':'acknowledged','assignee':'admin-b'})
        self.assertEqual(r.status_code,400)
        for status in ('acknowledged','resolved','open'):
            r=self.client.patch('/api/alerts/'+str(aid),headers=H,json={'status':status,'assignee':'admin-a','note':'Reviewed fixture'})
            self.assertEqual(r.status_code,200)
            detail=self.client.get('/api/alerts/'+str(aid)).json();self.assertEqual(detail['status'],status)
            self.assertEqual(detail['note'],'Reviewed fixture')

    def test_health_offline_quiet_recovery_maintenance(self):
        now=datetime.now(timezone.utc)
        with self.db:self.db.execute('UPDATE devices SET enrolled=? WHERE id=?',(stamp(now-timedelta(seconds=100)),self.did))
        self.e.tick(now)
        self.assertEqual(self.db.execute('SELECT health FROM devices WHERE id=?',(self.did,)).fetchone()[0],'offline')
        count=self.db.execute("SELECT COUNT(*) FROM notifications WHERE tenant=?",(self.tenant,)).fetchone()[0]
        self.e.tick(now);self.assertEqual(self.db.execute('SELECT COUNT(*) FROM notifications WHERE tenant=?',(self.tenant,)).fetchone()[0],count)
        r=self.client.post('/api/agent/heartbeat',headers={'Authorization':'Bearer '+self.key},json={'backlog':0,'checks':{},'error':''})
        self.assertEqual(r.status_code,200);self.e.tick()
        self.assertEqual(self.db.execute('SELECT health FROM devices WHERE id=?',(self.did,)).fetchone()[0],'healthy')
        self.client.patch('/api/devices/'+self.did,headers=H,json={'silence_seconds':1})
        self.e.tick();self.assertEqual(self.db.execute('SELECT health FROM devices WHERE id=?',(self.did,)).fetchone()[0],'quiet')
        self.client.patch('/api/devices/'+self.did,headers=H,json={'maintenance':True})
        self.assertEqual(self.send([self.event()]).status_code,409)
        self.assertEqual(self.db.execute('SELECT health FROM devices WHERE id=?',(self.did,)).fetchone()[0],'paused')

    def test_sla_boundary_ack_and_restart_dedup(self):
        now=datetime.now(timezone.utc);created=stamp(now-timedelta(hours=2))
        self.send([self.event(i) for i in range(20)])
        with self.db:
            self.db.execute('UPDATE alerts SET createdAt=?,severity=? WHERE tenant=?',(created,'high',self.tenant))
            self.db.execute("UPDATE devices SET enabled=0")
        self.e.tick(now-timedelta(milliseconds=1))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM notifications WHERE kind='sla'").fetchone()[0],0)
        with self.db:self.db.execute("UPDATE alerts SET status='acknowledged',ack_at=? WHERE id=(SELECT MIN(id) FROM alerts)",(stamp(),))
        self.e.tick(now);self.assertEqual(self.db.execute("SELECT COUNT(*) FROM notifications WHERE kind='sla'").fetchone()[0],0)
        with self.db:self.db.execute("UPDATE alerts SET status='open',ack_at=NULL")
        self.e.tick(now);self.assertEqual(self.db.execute("SELECT COUNT(*) FROM notifications WHERE kind='sla'").fetchone()[0],1)
        other=Engine(self.tmp.name);other.tick(now);other.close()
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM notifications WHERE kind='sla'").fetchone()[0],1)

    def test_import_export_provenance_and_validation(self):
        self.send([self.event()]);document=self.client.get('/api/export').json()
        r=self.post('/import',{'device':self.did,'document':document}).json();self.assertEqual(r['accepted'],1)
        r=self.post('/import',{'device':self.did,'document':document}).json();self.assertEqual(r['duplicates'],1)
        self.assertEqual(self.client.get('/api/alerts').json()['total'],1)
        imported=self.client.get('/api/events?origin=import').json()['events'][0]
        self.assertIn('import_provenance',imported['details'])
        self.assertEqual(self.post('/import',{'device':self.did2,'document':document}).status_code,404)
        document['events']=[{'message':'invalid'}]
        self.assertEqual(self.post('/import',{'device':self.did,'document':document}).json()['rejected'],1)

    def test_rule_lifecycle_and_scope(self):
        cfg=dict(name='Fixture rule',action='fixture_action',count=2,seconds=60,severity='medium',enabled=True,device=self.did)
        self.assertEqual(self.post('/rules',{'id':'CUSTOM-001','config':cfg}).status_code,200)
        self.send([self.event(1,'fixture_action'),self.event(2,'fixture_action')])
        self.assertEqual(self.client.get('/api/alerts').json()['total'],1)
        cfg['enabled']=False;self.post('/rules',{'id':'CUSTOM-001','config':cfg})
        self.assertEqual(self.post('/rules/CUSTOM-001/1/activate',{}).status_code,200)
        self.assertEqual(self.post('/rules',{'id':'WIN-010','config':{'enabled':False}}).status_code,200)
        self.send([self.event(3)]);self.assertEqual(self.client.get('/api/alerts').json()['total'],1)
        cfg['device']=self.did2;self.assertEqual(self.post('/rules',{'id':'CUSTOM-002','config':cfg}).status_code,404)

    def test_filters_report_and_retention(self):
        self.send([self.event(1,'test',username='alice'),self.event(2,'defender_disabled',username='bob')])
        r=self.client.get('/api/events?user=alice').json();self.assertEqual(r['total'],1)
        self.assertEqual(self.client.get('/api/report?user=alice').json()['total'],1)
        page=self.client.get('/api/events?order=oldest&limit=1').json()
        self.assertEqual(page['events'][0]['user'],'alice')
        self.assertEqual(self.client.get('/api/events?order=oldest&limit=1&before='+str(page['next'])).json()['events'][0]['user'],'bob')
        with self.db:self.db.execute('UPDATE events SET received=?',(stamp(datetime.now(timezone.utc)-timedelta(days=100)),))
        self.e.tick()
        self.assertEqual(self.client.get('/api/events').json()['total'],1) # unresolved evidence retained

    def test_email_failure_is_persistent_and_retried_later(self):
        with self.db:
            policy=self.e.policy(self.tenant);policy['email']='admin@example.invalid'
            self.db.execute('UPDATE policies SET config=? WHERE tenant=?',(json.dumps(policy),self.tenant))
            self.e.notify(self.tenant,'sla','Fixture only','email-test')
        with patch.dict('os.environ',{'NK_SMTP_HOST':''}):deliver_email(self.e)
        row=self.db.execute("SELECT * FROM notifications WHERE fingerprint='email-test'").fetchone()
        self.assertEqual(row['attempts'],1);self.assertEqual(row['delivered'],0);self.assertIn('not configured',row['error'])
        deliver_email(self.e);self.assertEqual(self.db.execute("SELECT attempts FROM notifications WHERE fingerprint='email-test'").fetchone()[0],1)

    def test_ai_grounding_retry_and_training_guards(self):
        self.send([self.event()])
        with self.db:
            policy=self.e.policy(self.tenant);policy['ai_model']='test-model'
            self.db.execute('UPDATE policies SET config=? WHERE tenant=?',(json.dumps(policy),self.tenant))
        with patch('backend.fleet_ai.ollama',return_value={'explanation':'Fixture','suggestions':[],'evidence_ids':[99999]}):cycle(self.e)
        a=self.client.get('/api/alerts/1').json();self.assertEqual(a['analysis_state'],'retry')
        with patch('backend.fleet_ai.ollama',return_value={'explanation':'Observed disabled state','suggestions':['Verify device state'],'evidence_ids':[1]}):cycle(self.e)
        self.assertEqual(self.client.get('/api/alerts/1').json()['analysis_state'],'complete')
        with self.assertRaises(ValueError):train_baseline(self.e,self.tenant,stamp(datetime.now(timezone.utc)-timedelta(days=1)),stamp())

    def test_baseline_training_calibration_and_evaluation(self):
        base=datetime.now(timezone.utc)-timedelta(hours=3)
        d=dict(self.db.execute('SELECT * FROM devices WHERE id=?',(self.did,)).fetchone())
        events=[]
        for i in range(85):
            row=self.event(i,'normal');row['timestamp']=stamp(base+timedelta(minutes=i));row['severity']='info'
            events.append(normalize(row))
        self.e.ingest(d,events)
        with self.db:model=train_baseline(self.e,self.tenant,stamp(base),stamp(base+timedelta(minutes=80)))
        self.assertEqual(model['metrics']['training_windows'],60)
        self.assertEqual(model['metrics']['validation_windows'],20)
        when=(base+timedelta(minutes=82)).replace(second=0,microsecond=0)
        with self.db:result=evaluate_model(self.e,self.tenant,model['id'],[dict(device=self.did,minute=when.isoformat(),suspicious=False)])
        self.assertEqual(result['tn'],1)
        with self.assertRaises(ValueError):evaluate_model(self.e,self.tenant,model['id'],[dict(device=self.did2,minute=when.isoformat(),suspicious=False)])


class AgentTests(unittest.TestCase):
    def test_ai_remote_model_is_refused_before_evidence_request(self):
        from unittest.mock import MagicMock
        opener=MagicMock()
        opener.open.return_value=io.BytesIO(json.dumps({'remote_host':'https://example.invalid','remote_model':'remote'}).encode())
        with patch('backend.fleet_ai.urllib.request.build_opener',return_value=opener):
            with self.assertRaisesRegex(ValueError,'Cloud/remote'):
                ollama('remote-model','Explain',{'private':'evidence'})
        self.assertEqual(opener.open.call_count,1)
        self.assertNotIn(b'evidence',opener.open.call_args.args[0].data)

    def test_transport_and_linux_parser(self):
        with self.assertRaises(ValueError):validate_url('http://192.168.1.2:8787')
        with self.assertRaises(ValueError):validate_url('https://user:pass@host:8787')
        self.assertEqual(validate_url('https://knight.example:8787/'),'https://knight.example:8787')
        row=linux_event({'MESSAGE':'Failed password for invalid user alice from 192.0.2.1 port 22 ssh2','__CURSOR':'test','__REALTIME_TIMESTAMP':'1700000000000000'})
        self.assertEqual((row['action'],row['user'],row['ip']),('login_failed','alice','192.0.2.1'))

    def test_outbox_survives_retry_and_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            agent=Agent({'url':'http://127.0.0.1:8787','token':'test'},folder)
            agent.save([{'external_id':'fixture'}],{'journal':'cursor-1'})
            with patch.object(agent.client,'post',side_effect=OSError('offline')):
                with self.assertRaises(OSError):agent.flush()
            self.assertEqual(agent.queued(),1);agent.db.close()
            agent=Agent({'url':'http://127.0.0.1:8787','token':'test'},folder)
            self.assertEqual(agent.state('journal',''),'cursor-1')
            with patch.object(agent.client,'post',return_value={'accepted':0,'duplicates':1}):agent.flush()
            self.assertEqual(agent.queued(),0);agent.db.close()


if __name__=='__main__':unittest.main()
