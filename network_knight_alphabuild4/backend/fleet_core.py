"""Persistent, tenant-scoped monitoring engine. No demonstration records are seeded."""
import hashlib
import json
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.detection import RULES, detect


def stamp(value=None):
    return (value or datetime.now(timezone.utc)).isoformat(timespec='milliseconds')


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ':' + hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 600000).hex()


def password_ok(password, stored):
    return secrets.compare_digest(password_hash(password, stored.split(':')[0]), stored)


def decode(row):
    item = dict(row)
    for name in ('details', 'eventIds', 'checks', 'config', 'evidence', 'metrics'):
        if name in item:
            item[name] = json.loads(item[name])
    return item


class Engine:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.directory / 'fleet.sqlite', check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
          PRAGMA journal_mode=WAL;
          PRAGMA foreign_keys=ON;
          CREATE TABLE IF NOT EXISTS companies(id TEXT PRIMARY KEY, name TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, tenant TEXT NOT NULL REFERENCES companies(id),
            username TEXT UNIQUE NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL, owner INTEGER DEFAULT 0,
            active INTEGER DEFAULT 1);
          CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id), expires TEXT);
          CREATE TABLE IF NOT EXISTS login_attempts(peer TEXT PRIMARY KEY, failures INTEGER, until TEXT);
          CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY, tenant TEXT REFERENCES companies(id), name TEXT,
            os TEXT, credential TEXT UNIQUE, enabled INTEGER DEFAULT 1, retired INTEGER DEFAULT 0,
            enrolled TEXT, last_seen TEXT, last_event TEXT, health TEXT DEFAULT 'waiting',
            detail TEXT DEFAULT '', checks TEXT DEFAULT '{}', backlog INTEGER DEFAULT 0,
            config TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, ts TEXT, source TEXT, host TEXT,
            ip TEXT, user TEXT, action TEXT, severity TEXT, message TEXT, port TEXT, origin TEXT,
            dataset TEXT NOT NULL, external_id TEXT NOT NULL, details TEXT,
            tenant TEXT NOT NULL, device TEXT NOT NULL, received TEXT NOT NULL, schema_version INTEGER DEFAULT 1);
          CREATE UNIQUE INDEX IF NOT EXISTS dedup ON events(tenant,device,source,external_id);
          CREATE INDEX IF NOT EXISTS scope_time ON events(tenant,device,ts);
          CREATE INDEX IF NOT EXISTS scope_receipt ON events(tenant,received);
          CREATE INDEX IF NOT EXISTS detection_window ON events(dataset,action,source,host,ip,user,ts);
          CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY, ruleId TEXT, title TEXT, severity TEXT,
            status TEXT, createdAt TEXT, updatedAt TEXT, group_key TEXT, dataset TEXT, eventIds TEXT,
            tenant TEXT, device TEXT, assignee TEXT DEFAULT '', note TEXT DEFAULT '',
            ack_at TEXT, resolved_at TEXT, explanation TEXT DEFAULT '', analysis_state TEXT DEFAULT 'pending',
            analysis_error TEXT DEFAULT '', rule_version INTEGER DEFAULT 1, model_version TEXT DEFAULT '', score REAL);
          CREATE INDEX IF NOT EXISTS alert_scope ON alerts(tenant,status,createdAt);
          CREATE TABLE IF NOT EXISTS health_history(id INTEGER PRIMARY KEY,tenant TEXT,device TEXT,at TEXT,state TEXT,detail TEXT);
          CREATE TABLE IF NOT EXISTS sources(tenant TEXT,device TEXT,source TEXT,last_event TEXT, PRIMARY KEY(tenant,device,source));
          CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY,tenant TEXT,kind TEXT,at TEXT,message TEXT,
            fingerprint TEXT UNIQUE, delivered INTEGER DEFAULT 0, attempts INTEGER DEFAULT 0,
            retry_at TEXT, error TEXT DEFAULT '', email TEXT DEFAULT '');
          CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,tenant TEXT,actor TEXT,at TEXT,action TEXT,detail TEXT);
          CREATE TABLE IF NOT EXISTS policies(tenant TEXT PRIMARY KEY,config TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS rules(id TEXT,tenant TEXT,version INTEGER,config TEXT,active INTEGER DEFAULT 0,
            created TEXT,author TEXT,validation TEXT DEFAULT '', PRIMARY KEY(tenant,id,version));
          CREATE UNIQUE INDEX IF NOT EXISTS active_rule ON rules(tenant,id) WHERE active=1;
          CREATE TABLE IF NOT EXISTS log_sessions(token TEXT PRIMARY KEY,user_id TEXT,tenant TEXT,boundary INTEGER);
          CREATE TABLE IF NOT EXISTS models(id TEXT PRIMARY KEY,tenant TEXT,created TEXT,config TEXT,metrics TEXT,active INTEGER DEFAULT 0);
          CREATE TABLE IF NOT EXISTS jobs(tenant TEXT,kind TEXT,cursor TEXT,error TEXT DEFAULT '', PRIMARY KEY(tenant,kind));
        ''')

    def audit(self, tenant, actor, action, detail):
        self.db.execute('INSERT INTO audit(tenant,actor,at,action,detail) VALUES(?,?,?,?,?)',
                        (tenant, actor, stamp(), action, json.dumps(detail)))

    def create_company(self, name, username, password, owner=False):
        tenant, user = secrets.token_hex(16), secrets.token_hex(16)
        with self.lock, self.db:
            self.db.execute('INSERT INTO companies VALUES(?,?)', (tenant, name))
            self.db.execute('INSERT INTO users(id,tenant,username,password,role,owner) VALUES(?,?,?,?,?,?)',
                            (user, tenant, username, password_hash(password), 'admin', int(owner)))
            config = dict(ack_minutes=dict(info=1440, low=480, medium=240, high=120, critical=15),
                          resolve_minutes=dict(info=2880, low=1440, medium=720, high=480, critical=60),
                          min_overdue=dict(info=1, low=1, medium=1, high=20, critical=1),
                          email='', retention_days=90, ai_model='', proposal_minutes=1440,
                          auto_activate=False, max_match_fraction=0.1)
            self.db.execute('INSERT INTO policies VALUES(?,?)', (tenant, json.dumps(config)))
            for rule in RULES:
                self.db.execute('INSERT INTO rules VALUES(?,?,?,?,?,?,?,?)',
                                (rule['id'], tenant, 1, json.dumps(dict(rule, enabled=True, builtin=True, device='')),
                                 1, stamp(), 'system', 'Built-in deterministic rule'))
        return tenant

    def enroll(self, tenant, name, os_name):
        device, token = secrets.token_hex(16), secrets.token_urlsafe(32)
        config = dict(heartbeat_seconds=30, offline_seconds=90, silence_seconds=0,
                      maintenance=False, windows=True, protection=True, journal=True, source_silence={})
        with self.lock, self.db:
            self.db.execute('INSERT INTO devices(id,tenant,name,os,credential,enrolled,config) VALUES(?,?,?,?,?,?,?)',
                            (device, tenant, name, os_name, digest(token), stamp(), json.dumps(config)))
        return device, token

    def policy(self, tenant):
        return json.loads(self.db.execute('SELECT config FROM policies WHERE tenant=?', (tenant,)).fetchone()[0])

    def notify(self, tenant, kind, message, fingerprint, at=None):
        self.db.execute('INSERT OR IGNORE INTO notifications(tenant,kind,at,message,fingerprint,email) VALUES(?,?,?,?,?,?)',
                        (tenant, kind, at or stamp(), message, fingerprint, self.policy(tenant)['email']))

    def alert(self, tenant, device, rule, title, severity, ids, group, version=1, score=None, model=''):
        existing = self.db.execute("SELECT id FROM alerts WHERE tenant=? AND device=? AND ruleId=? AND group_key=? AND status!='resolved'",
                                   (tenant, device, rule, group)).fetchone()
        if existing:
            return existing[0]
        cur = self.db.execute('''INSERT INTO alerts(tenant,device,ruleId,title,severity,status,createdAt,updatedAt,
            dataset,eventIds,group_key,rule_version,score,model_version) VALUES(?,?,?,?,?,'open',?,?,?,?,?,?,?,?)''',
                              (tenant, device, rule, title, severity, stamp(), stamp(), device, json.dumps(ids), group, version, score, model))
        return cur.lastrowid

    def ingest(self, device, rows, origin='collector'):
        count = 0
        with self.lock, self.db:
            rules = [decode(r) for r in self.db.execute('SELECT * FROM rules WHERE tenant=? AND active=1', (device['tenant'],))]
            enabled = {r['id'] for r in rules if r['config'].get('enabled') and
                       r['config'].get('builtin') and r['config'].get('device', '') in ('', device['id'])}
            for e in sorted(rows, key=lambda x: x['ts']):
                e = dict(e, tenant=device['tenant'], device=device['id'], host=device['name'], dataset=device['id'],
                         received=stamp(), origin=origin)
                values = dict(e, details=json.dumps(e['details']))
                cols = list(values)
                cur = self.db.execute(f"INSERT OR IGNORE INTO events({','.join(cols)}) VALUES({','.join('?' for _ in cols)})", list(values.values()))
                if not cur.rowcount:
                    continue
                e['id'] = cur.lastrowid
                count += 1
                # Imported historical evidence is searchable but cannot trigger live incident timers.
                if origin == 'collector':
                    detect(self.db, e, enabled=enabled, versions={r['id']:r['version'] for r in rules})
                    self.db.execute('UPDATE alerts SET tenant=?,device=?,rule_version=COALESCE((SELECT version FROM rules WHERE tenant=? AND rules.id=alerts.ruleId AND active=1),1) WHERE dataset=? AND tenant IS NULL',
                                    (device['tenant'], device['id'], device['tenant'], device['id']))
                    for rule in rules:
                        cfg = rule['config']
                        if cfg.get('builtin') or not cfg.get('enabled') or cfg.get('device', '') not in ('', device['id']):
                            continue
                        if cfg['action'] != e['action']:
                            continue
                        start = stamp(datetime.fromisoformat(e['ts']) - timedelta(seconds=cfg['seconds']))
                        matches = self.db.execute('SELECT id FROM events WHERE tenant=? AND device=? AND action=? AND origin=? AND ts BETWEEN ? AND ? ORDER BY id DESC LIMIT 1000',
                                                  (device['tenant'], device['id'], cfg['action'], 'collector', start, e['ts'])).fetchall()
                        if len(matches) >= cfg['count']:
                            self.alert(device['tenant'], device['id'], rule['id'], cfg['name'], cfg['severity'],
                                       [str(r[0]) for r in matches], device['id'], rule['version'])
                    self.db.execute('INSERT INTO sources VALUES(?,?,?,?) ON CONFLICT(tenant,device,source) DO UPDATE SET last_event=excluded.last_event',
                                    (device['tenant'], device['id'], e['source'], stamp()))
            if count and origin == 'collector':
                self.db.execute('UPDATE devices SET last_event=? WHERE id=?', (stamp(), device['id']))
        return dict(accepted=count, duplicates=len(rows)-count)

    def tick(self, current=None):
        """Runs independently of any browser; times and escalation dedup survive restart."""
        current = current or datetime.now(timezone.utc)
        at = stamp(current)
        with self.lock, self.db:
            for device in list(self.db.execute('SELECT * FROM devices WHERE retired=0')):
                cfg = json.loads(device['config'])
                elapsed = (current - datetime.fromisoformat(device['last_seen'] or device['enrolled'])).total_seconds()
                if not device['enabled'] or cfg['maintenance']:
                    health, detail = 'paused', 'Collection paused or maintenance enabled by administrator.'
                elif elapsed >= cfg['offline_seconds']:
                    health, detail = 'offline', 'No agent heartbeat within the configured contact deadline.'
                elif device['last_seen'] is None:
                    health, detail = 'waiting', 'Waiting for the first authenticated heartbeat.'
                elif device['detail']:
                    health, detail = 'degraded', device['detail']
                elif device['backlog']:
                    health, detail = 'backlog', f"{device['backlog']} records queued on this device."
                else:
                    health, detail = 'healthy', 'Agent is connected and reports no collection errors.'
                quiet = []
                if health == 'healthy':
                    if cfg['silence_seconds'] and (current-datetime.fromisoformat(device['last_event'] or device['enrolled'])).total_seconds() >= cfg['silence_seconds']:
                        quiet.append('all sources')
                    for source, seconds in cfg.get('source_silence', {}).items():
                        last = self.db.execute('SELECT last_event FROM sources WHERE tenant=? AND device=? AND source=?',
                                               (device['tenant'], device['id'], source)).fetchone()
                        if (current-datetime.fromisoformat(last[0] if last else device['enrolled'])).total_seconds() >= seconds:
                            quiet.append(source)
                    if quiet:
                        health, detail = 'quiet', 'Agent connected; no recent events from: ' + ', '.join(quiet) + '. This may be normal inactivity.'
                if health != device['health']:
                    self.db.execute("UPDATE alerts SET status='resolved',resolved_at=?,updatedAt=? WHERE tenant=? AND device=? AND ruleId='HEALTH' AND status!='resolved'",
                                    (at,at,device['tenant'],device['id']))
                    self.db.execute('UPDATE devices SET health=? WHERE id=?', (health, device['id']))
                    cur = self.db.execute('INSERT INTO health_history(tenant,device,at,state,detail) VALUES(?,?,?,?,?)',
                                         (device['tenant'], device['id'], at, health, detail))
                    self.notify(device['tenant'], 'health', device['name'] + ': ' + detail, f'health:{cur.lastrowid}', at)
                    if health in ('offline', 'degraded', 'quiet', 'backlog'):
                        self.alert(device['tenant'], device['id'], 'HEALTH', device['name'] + ': ' + health,
                                   'high' if health == 'offline' else 'medium', [], health)
                    if health in ('healthy', 'paused'):
                        self.db.execute("UPDATE alerts SET status='resolved',resolved_at=?,updatedAt=? WHERE tenant=? AND device=? AND ruleId='HEALTH' AND status!='resolved'",
                                        (at, at, device['tenant'], device['id']))
            for company in self.db.execute('SELECT id FROM companies').fetchall():
                tenant = company[0]
                policy = self.policy(tenant)
                for severity, minutes in policy['ack_minutes'].items():
                    for kind, duration in [('ack', minutes), ('resolution', policy['resolve_minutes'][severity])]:
                        cutoff = stamp(current-timedelta(minutes=duration))
                        where = "status='open' AND ack_at IS NULL" if kind == 'ack' else "status!='resolved'"
                        rows = self.db.execute(f'SELECT id,createdAt FROM alerts WHERE tenant=? AND severity=? AND {where} AND createdAt<=? ORDER BY id',
                                               (tenant, severity, cutoff)).fetchall()
                        if len(rows) >= policy['min_overdue'][severity]:
                            # Record membership: new overdue alerts create an updated grouped escalation.
                            fingerprint = digest(tenant + kind + severity + ','.join(str(r['id']) for r in rows))
                            self.notify(tenant, 'sla', f'{len(rows)} {severity} alerts are overdue for {kind} ({duration} minutes). Alert IDs: ' + ', '.join(str(r['id']) for r in rows), fingerprint, at)
                cutoff = stamp(current-timedelta(days=policy['retention_days']))
                self.db.execute('''DELETE FROM events WHERE tenant=? AND received<? AND id NOT IN
                    (SELECT CAST(value AS INTEGER) FROM alerts,json_each(alerts.eventIds) WHERE alerts.tenant=? AND alerts.status!='resolved')''',
                                (tenant, cutoff, tenant))
            self.db.execute('DELETE FROM sessions WHERE expires<?', (at,))

    def close(self):
        self.db.close()
