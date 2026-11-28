"""One launch: authenticated server, background jobs and this computer's agent."""
import argparse
import getpass
import json
import os
import platform
import socket
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path
import uvicorn
from backend.fleet import create_app

ROOT=Path(__file__).resolve().parent


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8787)
    parser.add_argument('--host',default='127.0.0.1')
    parser.add_argument('--hostname',action='append',default=[],help='Allowed browser/agent DNS hostname or IP (repeatable)')
    parser.add_argument('--cert');parser.add_argument('--key');parser.add_argument('--ca',help='CA PEM trusted by the local agent')
    parser.add_argument('--agent-url',help='Local agent URL matching the certificate hostname')
    parser.add_argument('--no-browser',action='store_true');parser.add_argument('--no-agent',action='store_true')
    args=parser.parse_args()
    if not 1<=args.port<=65535:parser.error('Port must be 1–65535')
    secure=bool(args.cert and args.key)
    if bool(args.cert)!=bool(args.key):parser.error('Supply both --cert and --key')
    if args.host not in ('127.0.0.1','localhost') and not secure:parser.error('Remote hosting requires --cert and --key; keep loopback for local HTTP')
    if args.host not in ('127.0.0.1','localhost') and not args.hostname:parser.error('Supply the reachable --hostname for remote hosting')
    with socket.socket() as probe:
        try:probe.bind((args.host,args.port))
        except OSError:parser.error('Port already in use. Stop the older Network Knight server or choose --port 8788')
    data=Path(os.environ.get('NETWORK_KNIGHT_FLEET_DATA',ROOT/'backend/fleet-data')).resolve()
    api=create_app(data,allowed_hosts=['127.0.0.1','localhost',*args.hostname],secure=secure)
    engine=api.state.engine
    if not engine.db.execute('SELECT 1 FROM users LIMIT 1').fetchone():
        print('First launch: create the server owner and first company. No default password is installed.',flush=True)
        name=input('Company name: ').strip() or 'My Lab'
        username=input('Admin username: ').strip() or 'admin'
        if len(name)>120 or len(username)>120:parser.error('Company name and username must be at most 120 characters')
        while True:
            password=getpass.getpass('Admin password (12+ characters): ')
            if 12<=len(password)<=256 and password.strip() and password==getpass.getpass('Confirm password: '):break
            print('Passwords must match and have at least 12 characters.')
        engine.create_company(name,username,password,owner=True)
    url=('https' if secure else 'http')+'://'+(args.hostname[0] if secure and args.hostname else '127.0.0.1')+':'+str(args.port)
    config=data/'local-agent/config.json'
    if not args.no_agent:
        if not config.exists():
            owner=engine.db.execute('SELECT tenant FROM users WHERE owner=1 LIMIT 1').fetchone()
            did,token=engine.enroll(owner[0],platform.node() or 'This computer',platform.system())
            config.parent.mkdir(parents=True,exist_ok=True)
            config.write_text(json.dumps(dict(url=args.agent_url or url,token=token,ca_file=args.ca or '',device=did)),encoding='utf-8')
            try:os.chmod(config,0o600)
            except OSError:pass
        else:
            current=json.loads(config.read_text());current.update(url=args.agent_url or url,ca_file=args.ca or '')
            config.write_text(json.dumps(current),encoding='utf-8')
    server=uvicorn.Server(uvicorn.Config(api,host=args.host,port=args.port,ssl_certfile=args.cert,ssl_keyfile=args.key,
                                       access_log=False,proxy_headers=False))
    stop=threading.Event();child=[]
    def ready():
        while not stop.wait(.2):
            if server.started:
                if not args.no_agent:
                    log=(data/'local-agent/agent.log').open('a',encoding='utf-8')
                    child.append((subprocess.Popen([sys.executable,str(ROOT/'agent/knight_agent.py'),'--config',str(config)],cwd=ROOT,stdout=log,stderr=log,
                                                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)),log))
                print('[READY] '+url+' — sign in to your dashboard.',flush=True)
                print('Keep this terminal open. Device health, collection errors and background-job status appear on the dashboard.',flush=True)
                if not args.no_browser:webbrowser.open(url)
                return
    thread=threading.Thread(target=ready,daemon=True);thread.start()
    try:server.run()
    finally:
        stop.set();thread.join(timeout=3)
        for process,log in child:
            if process.poll() is None:process.terminate()
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.kill();process.wait()
            log.close()
        engine.close()
    return 0


if __name__=='__main__':
    try:sys.exit(main())
    except (OSError,ValueError,KeyboardInterrupt) as exc:print('Network Knight stopped:',exc);sys.exit(1)
