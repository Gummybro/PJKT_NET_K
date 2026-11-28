"""Verify actual local OS collection over HTTP/TLS, isolated from the user's databases.

Only genuine local records are collected. Runtime artifacts stay in ignored verification-local/.
"""
import argparse
import json
import platform
import secrets
import sys
import threading
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
import uvicorn
from backend.fleet import create_app
from agent.knight_agent import Agent


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--serve',action='store_true');parser.add_argument('--tls',action='store_true');args=parser.parse_args()
    data=ROOT/'verification-local';api=create_app(data/'server',secure=args.tls);engine=api.state.engine
    secret_path=data/'browser-login.json'
    if not secret_path.exists():
        secret=secrets.token_urlsafe(24);tenant=engine.create_company('Local verification','verification-admin',secret,True)
        secret_path.write_text(json.dumps({'username':'verification-admin','password':secret}))
        did,token=engine.enroll(tenant,platform.node(),platform.system())
        (data/'agent-config.json').write_text(json.dumps(dict(device=did,token=token)))
    config=json.loads((data/'agent-config.json').read_text())
    config.update(url=('https' if args.tls else 'http')+'://127.0.0.1:8791',ca_file=str(ROOT/'certs/ca.pem') if args.tls else '')
    kwargs=dict(ssl_certfile=str(ROOT/'certs/server.pem'),ssl_keyfile=str(ROOT/'certs/server-key.pem')) if args.tls else {}
    server=uvicorn.Server(uvicorn.Config(api,host='127.0.0.1',port=8791,access_log=False,proxy_headers=False,**kwargs))
    thread=threading.Thread(target=server.run,daemon=True);thread.start()
    for _ in range(100):
        if server.started:break
        time.sleep(.1)
    if not server.started:raise RuntimeError('Verification server did not start')
    agent=Agent(config,data/'agent')
    try:
        agent.step();engine.tick()
        with engine.lock:
            count=engine.db.execute('SELECT COUNT(*) FROM events').fetchone()[0]
            device=dict(engine.db.execute('SELECT health,backlog,checks,detail FROM devices WHERE id=?',(config['device'],)).fetchone())
        result=dict(real_events=count,device=device,transport='HTTPS' if args.tls else 'HTTP',platform=platform.system())
        (data/'result.json').write_text(json.dumps(result,indent=2))
        print(json.dumps(result,indent=2),flush=True)
        if count==0:raise RuntimeError('No real events collected; inspect the collector error')
        if args.serve:
            print('Verification dashboard at '+config['url']+'; credentials in ignored verification-local/browser-login.json',flush=True)
            while True:time.sleep(5);agent.step()
    except KeyboardInterrupt:pass
    finally:
        agent.db.close();server.should_exit=True;thread.join(timeout=60)
        if not thread.is_alive():engine.close()


if __name__=='__main__':main()
