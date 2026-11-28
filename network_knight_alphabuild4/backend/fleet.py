"""Alpha 4 authenticated FastAPI server. Remote access requires direct TLS."""
import asyncio
import json
import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from backend.fleet_core import Engine, decode, digest, password_hash, password_ok, stamp
from backend.normalization import normalize, timestamp

ROOT = Path(__file__).resolve().parent.parent
SEVERITIES = ('info', 'low', 'medium', 'high', 'critical')


def bad(message):
    raise HTTPException(400, message)


def text(body, key, maximum=120, optional=False):
    value = body.get(key, '' if optional else None)
    if not isinstance(value, str) or len(value) > maximum or (not optional and not value.strip()):
        bad(f'{key}: enter text up to {maximum} characters')
    return value if key == 'password' else value.strip()


def integer(body, key, low, high):
    value = body.get(key)
    if type(value) is not int or not low <= value <= high:
        bad(f'{key}: enter a whole number from {low} to {high}')
    return value


def valid_password(body):
    value = text(body, 'password', 256)
    if len(value) < 12:
        bad('Use a password of at least 12 characters')
    return value


def create_app(directory=None, allowed_hosts=None, secure=False, worker=True):
    engine = Engine(directory or os.environ.get('NETWORK_KNIGHT_FLEET_DATA', ROOT / 'backend/fleet-data'))
    db, lock = engine.db, engine.lock
    hosts = set(allowed_hosts or ['127.0.0.1', 'localhost', 'testserver'])

    @asynccontextmanager
    async def lifespan(api):
        stop = asyncio.Event()
        async def loop(operation, health=False):
            while not stop.is_set():
                try:
                    await run_in_threadpool(operation)
                    if health:
                        api.state.worker_error = ''
                        api.state.worker_last = stamp()
                except Exception as exc:
                    api.state.worker_error = type(exc).__name__ + ': ' + str(exc)[:300]
                try:
                    await asyncio.wait_for(stop.wait(), timeout=10)
                except asyncio.TimeoutError:
                    pass
        from backend.fleet_ai import cycle, deliver_email
        tasks = [asyncio.create_task(loop(engine.tick, True)),
                 asyncio.create_task(loop(lambda: deliver_email(engine))),
                 asyncio.create_task(loop(lambda: cycle(engine)))] if worker else []
        yield
        stop.set()
        if tasks:
            await asyncio.gather(*tasks)

    api = FastAPI(title='Network Knight', version='4.0.0-alpha', lifespan=lifespan)
    api.state.engine, api.state.worker_error, api.state.worker_last = engine, '', None

    @api.middleware('http')
    async def boundary(req, call_next):
        if req.url.hostname not in hosts:
            return JSONResponse({'detail': 'Host not allowed; configure --hostname on the server'}, 403)
        origin = req.headers.get('origin')
        if origin and origin != str(req.base_url).rstrip('/'):
            return JSONResponse({'detail': 'Cross-origin access denied'}, 403)
        if secure and req.url.scheme != 'https':
            return JSONResponse({'detail': 'HTTPS required'}, 403)
        if req.method not in ('GET', 'HEAD', 'OPTIONS') and not req.url.path.startswith('/api/agent/'):
            if req.headers.get('x-network-knight') != 'dashboard':
                return JSONResponse({'detail': 'Dashboard header required'}, 403)
        response = await call_next(req)
        response.headers.update({'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'no-store',
                                 'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
        return response

    async def body(req):
        data = bytearray()
        async for part in req.stream():
            data.extend(part)
            if len(data) > 1048576:
                raise HTTPException(413, 'Maximum request size is 1 MiB; use smaller batches')
        try:
            value = json.loads(data)
            if not isinstance(value, dict):
                raise ValueError()
            return value
        except (ValueError, UnicodeError):
            bad('Expected a JSON object')

    def user(req, role='viewer'):
        token = digest(req.cookies.get('nk_session', ''))
        with lock:
            row = db.execute('''SELECT users.* FROM sessions JOIN users ON users.id=sessions.user_id
                WHERE sessions.token=? AND sessions.expires>? AND users.active=1''', (token, stamp())).fetchone()
        if row is None:
            raise HTTPException(401, 'Sign in to Network Knight')
        if {'viewer': 0, 'analyst': 1, 'admin': 2}[row['role']] < {'viewer': 0, 'analyst': 1, 'admin': 2}[role]:
            raise HTTPException(403, f'{role.capitalize()} access required')
        return dict(row)

    def owned(table, item, tenant):
        # table is a code constant, never a request parameter.
        row = db.execute(f'SELECT * FROM {table} WHERE id=? AND tenant=?', (item, tenant)).fetchone()
        if not row:
            raise HTTPException(404, 'Record not found in your company')
        return row

    def agent(req):
        value = req.headers.get('authorization', '')
        token = value.removeprefix('Bearer ') if value.startswith('Bearer ') else ''
        with lock:
            row = db.execute('SELECT * FROM devices WHERE credential=? AND retired=0', (digest(token),)).fetchone()
        if row is None:
            raise HTTPException(401, 'Device credential invalid or revoked')
        return dict(row)

    @api.get('/api/health')
    def health():
        return dict(name='Network Knight', version='4.0.0-alpha', backend='FastAPI', storage='SQLite')

    @api.post('/api/login')
    async def login(req: Request):
        data = await body(req)
        username, password = text(data, 'username'), text(data, 'password', 256)
        peer = req.client.host if req.client else 'local'
        with lock, db:
            attempts = db.execute('SELECT * FROM login_attempts WHERE peer=?', (peer,)).fetchone()
            if attempts and attempts['failures'] >= 10 and attempts['until'] > stamp():
                raise HTTPException(429, 'Too many failed sign-ins. Try again in 15 minutes.')
            row = db.execute('SELECT * FROM users WHERE username=? AND active=1', (username,)).fetchone()
            # Also perform password work for unknown usernames.
            valid = password_ok(password, row['password']) if row else password_ok(password, password_hash('unused-password'))
            if row is None or not valid:
                failures = attempts['failures'] + 1 if attempts and attempts['until'] > stamp() else 1
                db.execute('INSERT OR REPLACE INTO login_attempts VALUES(?,?,?)', (peer, failures, stamp(datetime.now(timezone.utc)+timedelta(minutes=15))))
                db.commit()
                raise HTTPException(401, 'Incorrect username or password')
            db.execute('DELETE FROM login_attempts WHERE peer=?', (peer,))
            token = secrets.token_urlsafe(32)
            db.execute('INSERT INTO sessions VALUES(?,?,?)', (digest(token), row['id'], stamp(datetime.now(timezone.utc)+timedelta(hours=8))))
            engine.audit(row['tenant'], row['username'], 'login', {})
        response = JSONResponse({'ok': True})
        response.set_cookie('nk_session', token, httponly=True, secure=secure, samesite='strict', max_age=28800)
        return response

    @api.post('/api/logout')
    def logout(req: Request):
        with lock, db:
            db.execute('DELETE FROM sessions WHERE token=?', (digest(req.cookies.get('nk_session', '')),))
        response = JSONResponse({'ok': True})
        response.delete_cookie('nk_session')
        return response

    @api.get('/api/me')
    def me(req: Request):
        u = user(req)
        with lock:
            company = db.execute('SELECT name FROM companies WHERE id=?', (u['tenant'],)).fetchone()[0]
        return dict(username=u['username'], role=u['role'], owner=bool(u['owner']), company=company)

    @api.post('/api/companies')
    async def company(req: Request):
        u = user(req, 'admin')
        if not u['owner']:
            raise HTTPException(403, 'Server owner required to create a company')
        data = await body(req)
        try:
            tenant = engine.create_company(text(data, 'name'), text(data, 'username'), valid_password(data))
        except sqlite3.IntegrityError:
            bad('Username already exists')
        with lock, db:
            engine.audit(u['tenant'], u['username'], 'company_created', {'id': tenant})
        return dict(created=True)

    @api.get('/api/users')
    def users(req: Request):
        u = user(req, 'admin')
        with lock:
            return [dict(r) for r in db.execute('SELECT id,username,role,active FROM users WHERE tenant=?', (u['tenant'],))]

    @api.post('/api/users')
    async def add_user(req: Request):
        u = user(req, 'admin')
        data = await body(req)
        role = data.get('role')
        if role not in ('viewer', 'analyst', 'admin'):
            bad('Choose viewer, analyst or admin')
        username, hashed = text(data, 'username'), password_hash(valid_password(data))
        try:
            with lock, db:
                db.execute('INSERT INTO users(id,tenant,username,password,role) VALUES(?,?,?,?,?)',
                           (secrets.token_hex(16), u['tenant'], username, hashed, role))
                engine.audit(u['tenant'], u['username'], 'user_created', {'username': username, 'role': role})
        except sqlite3.IntegrityError:
            bad('Username already exists')
        return dict(created=True)

    @api.patch('/api/users/{uid}')
    async def change_user(uid: str, req: Request):
        u = user(req, 'admin')
        data = await body(req)
        with lock, db:
            r = owned('users', uid, u['tenant'])
            if r['owner'] or uid == u['id']:
                bad('Cannot change your own access or server-owner access here')
            role = data.get('role', r['role'])
            active = data.get('active', bool(r['active']))
            if role not in ('viewer', 'analyst', 'admin') or type(active) is not bool:
                bad('Invalid role or active state')
            hashed = password_hash(valid_password(data)) if 'password' in data else r['password']
            db.execute('UPDATE users SET role=?,active=?,password=? WHERE id=?', (role, int(active), hashed, uid))
            db.execute('DELETE FROM sessions WHERE user_id=?', (uid,))
            engine.audit(u['tenant'], u['username'], 'user_changed', {'user': uid, 'role': role, 'active': active})
        return dict(updated=True)

    @api.get('/api/devices')
    def devices(req: Request):
        u = user(req)
        with lock:
            result = []
            for row in db.execute('SELECT * FROM devices WHERE tenant=? ORDER BY name', (u['tenant'],)):
                d = decode(row)
                d.pop('credential')
                d['sources'] = [dict(s) for s in db.execute('SELECT source,last_event FROM sources WHERE tenant=? AND device=?', (u['tenant'], d['id']))]
                result.append(d)
            return result

    @api.post('/api/devices')
    async def enroll(req: Request):
        u = user(req, 'admin')
        data = await body(req)
        os_name = data.get('os')
        if os_name not in ('Windows', 'Linux'):
            bad('Supported devices: Windows or Linux')
        device, token = engine.enroll(u['tenant'], text(data, 'name'), os_name)
        with lock, db:
            engine.audit(u['tenant'], u['username'], 'device_enrolled', {'device': device})
        return dict(device=device, token=token, message='Copy this credential now. It is not shown again.')

    @api.post('/api/devices/{did}/rotate')
    def rotate(did: str, req: Request):
        u = user(req, 'admin')
        token = secrets.token_urlsafe(32)
        with lock, db:
            owned('devices', did, u['tenant'])
            db.execute('UPDATE devices SET credential=? WHERE id=?', (digest(token), did))
            engine.audit(u['tenant'], u['username'], 'device_key_rotated', {'device': did})
        return dict(token=token)

    @api.patch('/api/devices/{did}')
    async def configure_device(did: str, req: Request):
        u = user(req, 'admin')
        data = await body(req)
        with lock, db:
            row = owned('devices', did, u['tenant'])
            cfg = json.loads(row['config'])
            for key in ('maintenance', 'windows', 'protection', 'journal'):
                if key in data:
                    if type(data[key]) is not bool:
                        bad(key + ' must be true or false')
                    cfg[key] = data[key]
            for key, low in [('offline_seconds', 90), ('silence_seconds', 0)]:
                if key in data:
                    cfg[key] = integer(data, key, low, 604800)
            if 'source_silence' in data:
                rules = data['source_silence']
                if not isinstance(rules, dict) or len(rules)>20 or any(not isinstance(k,str) or not k or len(k)>80 or type(v) is not int or not 60<=v<=604800 for k,v in rules.items()):
                    bad('source_silence must map source names to deadlines of 60–604800 seconds')
                cfg['source_silence'] = rules
            enabled, retired = data.get('enabled', bool(row['enabled'])), data.get('retired', bool(row['retired']))
            if type(enabled) is not bool or type(retired) is not bool:
                bad('Invalid device state')
            if row['retired'] and not retired:
                bad('Enroll a new device to replace a retired device')
            db.execute('UPDATE devices SET enabled=?,retired=?,config=?,credential=? WHERE id=?',
                       (int(enabled), int(retired), json.dumps(cfg), digest(secrets.token_urlsafe(32)) if retired else row['credential'], did))
            engine.audit(u['tenant'], u['username'], 'device_configured', {'device': did, 'enabled': enabled, 'retired': retired, 'config': cfg})
        engine.tick()
        return dict(updated=True)

    @api.post('/api/agent/heartbeat')
    async def heartbeat(req: Request):
        d = agent(req)
        data = await body(req)
        checks = data.get('checks', {})
        if not isinstance(checks, dict) or len(checks)>12 or any(k not in ('defender', 'firewall:Domain', 'firewall:Private', 'firewall:Public') or type(v) is not bool for k,v in checks.items()):
            bad('Invalid protection checks')
        detail = text(data, 'error', 2000, True)
        backlog = integer(data, 'backlog', 0, 10000000)
        with lock, db:
            db.execute('UPDATE devices SET last_seen=?,detail=?,backlog=?,checks=? WHERE id=?', (stamp(), detail, backlog, json.dumps(checks), d['id']))
        return dict(enabled=bool(d['enabled']), config=json.loads(d['config']))

    @api.post('/api/agent/events')
    async def collect(req: Request):
        d = agent(req)
        if not d['enabled'] or json.loads(d['config'])['maintenance']:
            raise HTTPException(409, 'Collection paused; retain queued events until resumed')
        data = await body(req)
        rows = data.get('events')
        if not isinstance(rows, list) or not 1 <= len(rows) <= 200:
            bad('Send 1–200 events')
        try:
            normalized = [normalize(e) for e in rows]
            if any(not e['external_id'] for e in normalized):
                raise ValueError('Every event requires a stable external_id for retry deduplication')
            return engine.ingest(d, normalized)
        except (ValueError, TypeError) as exc:
            bad(str(exc))

    def scope(req, u, alias=''):
        prefix = alias + '.' if alias else ''
        clauses, args = [prefix+'tenant=?'], [u['tenant']]
        for key in ('device', 'severity', 'source', 'user', 'ip', 'origin'):
            if req.query_params.get(key):
                clauses.append(prefix+key+'=?')
                args.append(req.query_params[key])
        for key, operator in [('from', '>='), ('until', '<=')]:
            if req.query_params.get(key):
                try:
                    value = timestamp(req.query_params[key])
                except ValueError as exc:
                    bad(str(exc))
                clauses.append(prefix+'ts'+operator+'?')
                args.append(value)
        q = req.query_params.get('q', '')[:200]
        if q:
            clauses.append('('+' OR '.join(prefix+k+' LIKE ?' for k in ('message','action','host','user','ip','source'))+')')
            args.extend(['%'+q+'%']*6)
        if req.query_params.get('session'):
            session = db.execute('SELECT boundary FROM log_sessions WHERE token=? AND user_id=? AND tenant=?',
                                 (req.query_params['session'], u['id'], u['tenant'])).fetchone()
            if not session:
                bad('Open a new log session first')
            clauses.append(prefix+'id>?')
            args.append(session[0])
        return ' AND '.join(clauses), args

    @api.post('/api/log-sessions')
    async def new_session(req: Request):
        u = user(req)
        data = await body(req)
        token = text(data, 'token', 100)
        with lock, db:
            existing = db.execute('SELECT user_id FROM log_sessions WHERE token=?', (token,)).fetchone()
            if existing and existing[0] != u['id']:
                bad('Session belongs to another user')
            db.execute('INSERT OR IGNORE INTO log_sessions VALUES(?,?,?,?)',
                       (token, u['id'], u['tenant'], db.execute('SELECT COALESCE(MAX(id),0) FROM events WHERE tenant=?', (u['tenant'],)).fetchone()[0]))
        return dict(token=token)

    @api.post('/api/log-sessions/{token}/reset')
    def reset_session(token: str, req: Request):
        u = user(req, 'admin')
        with lock, db:
            cur = db.execute('UPDATE log_sessions SET boundary=(SELECT COALESCE(MAX(id),0) FROM events WHERE tenant=?) WHERE token=? AND user_id=? AND tenant=?',
                             (u['tenant'], token, u['id'], u['tenant']))
            if not cur.rowcount:
                raise HTTPException(404, 'Session not found')
            engine.audit(u['tenant'], u['username'], 'session_reset', {'token': token, 'deleted': 0})
        return dict(reset=True, deleted=0)

    @api.get('/api/events')
    def events(req: Request, before: int = 0, limit: int = 50):
        u = user(req)
        limit = min(max(limit, 1), 200)
        oldest = req.query_params.get('order') == 'oldest'
        with lock:
            where, args = scope(req, u)
            total = db.execute('SELECT COUNT(*) FROM events WHERE '+where, args).fetchone()[0]
            if before:
                where += ' AND id>?' if oldest else ' AND id<?'
                args.append(before)
            rows = [decode(r) for r in db.execute('SELECT * FROM events WHERE '+where+(' ORDER BY id ASC LIMIT ?' if oldest else ' ORDER BY id DESC LIMIT ?'), args+[limit+1])]
        return dict(total=total, events=rows[:limit], next=rows[limit-1]['id'] if len(rows)>limit else None)

    @api.get('/api/export')
    def export(req: Request, before: int = 0):
        u = user(req, 'analyst')
        result = events(req, before, 200)
        return dict(format='network-knight-events', schema_version=1, exported_at=stamp(), company=u['tenant'],
                    scope=dict(req.query_params), total=result['total'], next=result['next'], events=result['events'],
                    note='One page, up to 200 records. Follow next as before with the same filters to export remaining pages.')

    @api.post('/api/import')
    async def import_events(req: Request):
        u = user(req, 'admin')
        data = await body(req)
        with lock:
            d = dict(owned('devices', text(data, 'device'), u['tenant']))
        document = data.get('document', {})
        if not isinstance(document, dict) or document.get('format')!='network-knight-events' or document.get('schema_version')!=1:
            bad('Expected Network Knight schema version 1 export')
        rows = document.get('events')
        if not isinstance(rows, list) or not 1<=len(rows)<=200:
            bad('Import 1–200 records at a time')
        normalized, errors = [], []
        for i, row in enumerate(rows):
            try:
                e = normalize(row)
                if not e['external_id']:
                    raise ValueError('external_id required')
                provenance = {k: row.get(k) for k in ('tenant','device','host','origin','received','schema_version')}
                e['details'] = dict(e['details'], import_provenance=provenance)
                e['external_id'] = 'import:'+digest(str(document.get('company'))+str(row.get('device'))+e['source']+e['external_id'])
                normalized.append(e)
            except (ValueError,TypeError) as exc:
                errors.append({'row': i+1, 'error': str(exc)})
        result = engine.ingest(d, normalized, 'import')
        with lock, db:
            engine.audit(u['tenant'], u['username'], 'import', dict(result, rejected=len(errors), device=d['id']))
        return dict(result, errors=errors, rejected=len(errors))

    @api.get('/api/alerts')
    def alerts(req: Request, before: int = 0):
        u = user(req)
        clauses, values = ['tenant=?'], [u['tenant']]
        for name in ('device','severity','status','assignee'):
            if req.query_params.get(name):
                clauses.append(name+'=?')
                values.append(req.query_params[name])
        where = ' AND '.join(clauses)
        with lock:
            total = db.execute('SELECT COUNT(*) FROM alerts WHERE '+where, values).fetchone()[0]
            if before:
                where += ' AND id<?'; values.append(before)
            rows = [decode(r) for r in db.execute('SELECT * FROM alerts WHERE '+where+' ORDER BY id DESC LIMIT 51', values)]
        return dict(alerts=rows[:50], total=total, next=rows[49]['id'] if len(rows)>50 else None)

    @api.get('/api/alerts/{aid}')
    def alert_detail(aid: int, req: Request):
        u = user(req)
        with lock:
            a = decode(owned('alerts', aid, u['tenant']))
            a['evidence'] = [decode(r) for r in db.execute('SELECT * FROM events WHERE tenant=? AND device=? AND id IN (SELECT value FROM json_each(?)) ORDER BY id',
                                                        (u['tenant'], a['device'], json.dumps(a['eventIds'])))]
            a['missing_evidence'] = len(a['eventIds']) - len(a['evidence'])
            p = engine.policy(u['tenant'])
            a['ack_deadline'] = stamp(datetime.fromisoformat(a['createdAt'])+timedelta(minutes=p['ack_minutes'][a['severity']]))
            a['resolve_deadline'] = stamp(datetime.fromisoformat(a['createdAt'])+timedelta(minutes=p['resolve_minutes'][a['severity']]))
        return a

    @api.patch('/api/alerts/{aid}')
    async def update_alert(aid: int, req: Request):
        u = user(req, 'analyst')
        data = await body(req)
        with lock, db:
            row = owned('alerts', aid, u['tenant'])
            status = data.get('status', row['status'])
            if status not in ('open','acknowledged','resolved'):
                bad('Invalid alert status')
            assignee = text(data, 'assignee', optional=True) if 'assignee' in data else row['assignee']
            if assignee and not db.execute('SELECT 1 FROM users WHERE tenant=? AND username=? AND role IN (?,?) AND active=1', (u['tenant'],assignee,'admin','analyst')).fetchone():
                bad('Assignee must be an active analyst or administrator in your company')
            note = text(data, 'note', 4000, True) if 'note' in data else row['note']
            ack = None if status=='open' else row['ack_at'] or stamp()
            resolved = (row['resolved_at'] or stamp()) if status=='resolved' else None
            db.execute('UPDATE alerts SET status=?,assignee=?,note=?,ack_at=?,resolved_at=?,updatedAt=? WHERE id=?',
                       (status,assignee,note,ack,resolved,stamp(),aid))
            engine.audit(u['tenant'],u['username'],'alert_updated',dict(id=aid,status=status,assignee=assignee,note=note))
        return dict(updated=True)

    @api.get('/api/summary')
    def summary(req: Request):
        u = user(req)
        with lock:
            where, args = scope(req,u)
            count = db.execute('SELECT COUNT(*) FROM events WHERE '+where,args).fetchone()[0]
            by_severity = {r[0]:r[1] for r in db.execute('SELECT severity,COUNT(*) FROM events WHERE '+where+' GROUP BY severity',args)}
            statuses = {r[0]:r[1] for r in db.execute('SELECT status,COUNT(*) FROM alerts WHERE tenant=? GROUP BY status',(u['tenant'],))}
            affected = [dict(r) for r in db.execute('SELECT host,device,COUNT(*) AS events FROM events WHERE '+where+' GROUP BY device,host',args)]
            notices = [dict(r) for r in db.execute('SELECT * FROM notifications WHERE tenant=? ORDER BY id DESC LIMIT 30',(u['tenant'],))]
            health = [dict(r) for r in db.execute('SELECT * FROM health_history WHERE tenant=? ORDER BY id DESC LIMIT 50',(u['tenant'],))]
            jobs = [dict(r) for r in db.execute('SELECT * FROM jobs WHERE tenant=?',(u['tenant'],))]
            return dict(total=count,by_severity=by_severity,alerts=statuses,devices=affected,notifications=notices,
                        health_history=health,jobs=jobs,worker_error=api.state.worker_error,worker_last=api.state.worker_last,
                        scope=dict(req.query_params),note='Event totals use selected filters. Alert totals are current company-wide totals; health and notifications show the most recent 50 and 30 entries.')

    @api.get('/api/report')
    def report(req: Request):
        user(req,'analyst')
        result = summary(req)
        result['generated_at']=stamp()
        result['narrative']=f"The selected scope contains {result['total']} retained events from {len(result['devices'])} devices. {result['alerts'].get('open',0)} alerts remain open across the company. Review collection gaps before interpreting an absence of events as an absence of risk. Imported records are historical evidence; they do not trigger live alerts."
        return result

    @api.get('/api/policy')
    def policy(req: Request):
        u=user(req,'admin')
        with lock:
            return engine.policy(u['tenant'])

    @api.put('/api/policy')
    async def save_policy(req: Request):
        u=user(req,'admin'); data=await body(req)
        with lock,db:
            cfg=engine.policy(u['tenant'])
            for key in ('ack_minutes','resolve_minutes','min_overdue'):
                if key in data:
                    obj=data[key]
                    if not isinstance(obj,dict) or set(obj)!=set(SEVERITIES) or any(type(v) is not int or not 1<=v<=100000 for v in obj.values()):
                        bad(key+' must contain a positive integer for each severity')
                    cfg[key]=obj
            for key,low,high in [('retention_days',1,3650),('proposal_minutes',15,10080)]:
                if key in data: cfg[key]=integer(data,key,low,high)
            if 'email' in data:
                cfg['email']=text(data,'email',254,True)
                if cfg['email'] and ('@' not in cfg['email'] or '\n' in cfg['email'] or '\r' in cfg['email']): bad('Invalid email address')
            if 'ai_model' in data:
                cfg['ai_model']=text(data,'ai_model',120,True)
            if 'auto_activate' in data:
                if type(data['auto_activate']) is not bool: bad('auto_activate must be boolean')
                cfg['auto_activate']=data['auto_activate']
            if 'max_match_fraction' in data:
                value=data['max_match_fraction']
                if type(value) not in (float,int) or not 0<value<=0.5: bad('max_match_fraction must be >0 and <=0.5')
                cfg['max_match_fraction']=value
            db.execute('UPDATE policies SET config=? WHERE tenant=?',(json.dumps(cfg),u['tenant']))
            engine.audit(u['tenant'],u['username'],'policy_updated',cfg)
        return cfg

    @api.get('/api/rules')
    def rules(req: Request):
        u=user(req)
        with lock:
            return [decode(r) for r in db.execute('SELECT * FROM rules WHERE tenant=? ORDER BY id,version DESC',(u['tenant'],))]

    @api.post('/api/rules')
    async def save_rule(req: Request):
        from backend.fleet_ai import validate_rule
        u=user(req,'admin'); data=await body(req)
        rid=text(data,'id',80); cfg=data.get('config')
        with lock,db:
            old=db.execute('SELECT * FROM rules WHERE tenant=? AND id=? ORDER BY version DESC LIMIT 1',(u['tenant'],rid)).fetchone()
            if old and json.loads(old['config']).get('builtin'):
                base=json.loads(old['config'])
                if not isinstance(cfg,dict) or type(cfg.get('enabled')) is not bool: bad('enabled must be boolean')
                base.update(enabled=cfg['enabled'],device=cfg.get('device','')); cfg=base
            else:
                try: cfg=validate_rule(cfg)
                except ValueError as exc: bad(str(exc))
                if rid.startswith(('WIN-','AUTH-','HEALTH','ML-')): bad('Use a custom rule ID, for example CUSTOM-001')
            if cfg.get('device'): owned('devices',cfg['device'],u['tenant'])
            version=(old['version']+1) if old else 1
            db.execute('UPDATE rules SET active=0 WHERE tenant=? AND id=?',(u['tenant'],rid))
            db.execute('INSERT INTO rules VALUES(?,?,?,?,?,?,?,?)',(rid,u['tenant'],version,json.dumps(cfg),1,stamp(),u['username'],'Administrator configured'))
            engine.audit(u['tenant'],u['username'],'rule_version_created',dict(id=rid,version=version))
        return dict(version=version)

    @api.post('/api/rules/{rid}/{version}/activate')
    def activate_rule(rid: str, version: int, req: Request):
        from backend.fleet_ai import rule_test
        u=user(req,'admin')
        with lock,db:
            row=db.execute('SELECT * FROM rules WHERE tenant=? AND id=? AND version=?',(u['tenant'],rid,version)).fetchone()
            if not row: raise HTTPException(404,'Rule version not found')
            cfg=json.loads(row['config'])
            result=rule_test(engine,u['tenant'],cfg) if not cfg.get('builtin') else {'pass':True}
            if row['author']=='AI' and not result['pass']: bad('AI candidate fails validation; review its evidence before activation')
            db.execute('UPDATE rules SET active=0 WHERE tenant=? AND id=?',(u['tenant'],rid))
            db.execute('UPDATE rules SET active=1 WHERE tenant=? AND id=? AND version=?',(u['tenant'],rid,version))
            engine.audit(u['tenant'],u['username'],'rule_activated_or_restored',dict(id=rid,version=version,validation=result))
        return dict(activated=True)

    @api.post('/api/rules/test')
    async def test_rule(req: Request):
        from backend.fleet_ai import validate_rule,rule_test
        u=user(req,'admin'); data=await body(req)
        try: cfg=validate_rule(data.get('config'))
        except ValueError as exc: bad(str(exc))
        with lock:
            if cfg.get('device'): owned('devices',cfg['device'],u['tenant'])
            return rule_test(engine,u['tenant'],cfg)

    @api.get('/api/audit')
    def audit(req: Request, before: int=0):
        u=user(req,'admin')
        with lock:
            return [dict(r) for r in db.execute('SELECT * FROM audit WHERE tenant=? AND (?=0 OR id<?) ORDER BY id DESC LIMIT 100',(u['tenant'],before,before))]

    @api.get('/api/models')
    def models(req: Request):
        u=user(req,'admin')
        with lock:
            return [decode(r) for r in db.execute('SELECT * FROM models WHERE tenant=? ORDER BY created DESC',(u['tenant'],))]

    @api.post('/api/models/train')
    async def train(req: Request):
        from backend.fleet_ai import train_baseline
        u=user(req,'admin'); data=await body(req)
        if data.get('confirmed_normal') is not True: bad('Confirm the selected training period contains reviewed normal activity')
        try:
            start,end=timestamp(data.get('from')),timestamp(data.get('until'))
            with lock,db:
                result=train_baseline(engine,u['tenant'],start,end)
                engine.audit(u['tenant'],u['username'],'model_trained',result)
            return result
        except ValueError as exc: bad(str(exc))

    @api.post('/api/models/{mid}/activate')
    def activate_model(mid: str,req: Request):
        u=user(req,'admin')
        with lock,db:
            owned('models',mid,u['tenant'])
            db.execute('UPDATE models SET active=0 WHERE tenant=?',(u['tenant'],))
            db.execute('UPDATE models SET active=1 WHERE id=?',(mid,))
            engine.audit(u['tenant'],u['username'],'model_activated',dict(id=mid))
        return dict(activated=True)

    @api.post('/api/models/{mid}/evaluate')
    async def evaluate(mid: str,req: Request):
        from backend.fleet_ai import evaluate_model
        u=user(req,'admin');data=await body(req)
        try:
            with lock,db:
                result=evaluate_model(engine,u['tenant'],mid,data.get('cases'))
                engine.audit(u['tenant'],u['username'],'model_evaluated',dict(id=mid,cases=len(data['cases'])))
                return result
        except ValueError as exc:bad(str(exc))

    @api.get('/{path:path}')
    def frontend(path: str):
        if path.startswith(('api/','backend/','.')): raise HTTPException(404)
        dist=(ROOT/'dist').resolve(); target=(dist/path).resolve()
        if not target.is_relative_to(dist): raise HTTPException(404)
        if target.is_file(): return FileResponse(target)
        if '.' not in path and (dist/'index.html').exists(): return FileResponse(dist/'index.html')
        raise HTTPException(404,'Build the React dashboard first')

    return api
