"""Local collector controls using an authenticated dashboard administrator account."""
import argparse
import getpass
import http.cookiejar
import json
import os
import ssl
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('service',choices=['windows','protection','all']);p.add_argument('--enable',action='store_true');args=p.parse_args()
    data=Path(os.environ.get('NETWORK_KNIGHT_FLEET_DATA',ROOT/'backend/fleet-data'))
    config=json.loads((data/'local-agent/config.json').read_text())
    opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
                                      urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=config.get('ca_file') or None)))
    def request(path,body,method='POST'):
        req=urllib.request.Request(config['url']+path,data=json.dumps(body).encode(),method=method,headers={'Content-Type':'application/json','X-Network-Knight':'dashboard'})
        with opener.open(req,timeout=10) as reply:return json.load(reply)
    request('/api/login',dict(username=input('Dashboard administrator username: ').strip(),password=getpass.getpass('Password: ')))
    try:
        values={k:args.enable for k in (['windows','protection','journal'] if args.service=='all' else [args.service])}
        request('/api/devices/'+config['device'],values,'PATCH')
        print('Saved. The agent applies the setting at its next heartbeat. Check Devices for status.')
    finally:request('/api/logout',{})


if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError) as exc:print('Unable to change monitoring:',exc);raise SystemExit(1)
