"""Create an isolated lab CA and server certificate. Does not change OS trust."""
import argparse
import ipaddress
import os
import re
import shutil
import subprocess
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--hostname',required=True);p.add_argument('--ip',action='append',default=[])
    p.add_argument('--out',default='certs');args=p.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{0,252}',args.hostname):p.error('Use a plain DNS hostname or IP')
    openssl=shutil.which('openssl') or (r'C:\Program Files\Git\mingw64\bin\openssl.exe' if os.name=='nt' else None)
    if not openssl or not Path(openssl).exists():p.error('Install Git for Windows (includes OpenSSL), or openssl on Linux')
    out=Path(args.out).resolve();out.mkdir(parents=True,exist_ok=True)
    if any((out/name).exists() for name in ('ca-key.pem','ca.pem','server-key.pem','server.pem')):p.error('Certificate files already exist. Use another --out directory to avoid replacing trust.')
    names=['DNS:'+args.hostname,'DNS:localhost','IP:127.0.0.1']
    try:names.extend('IP:'+str(ipaddress.ip_address(v)) for v in args.ip)
    except ValueError as exc:p.error(str(exc))
    (out/'server.ext').write_text('subjectAltName='+','.join(names)+'\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\n')
    commands=[['req','-x509','-newkey','rsa:3072','-sha256','-nodes','-days','180','-keyout','ca-key.pem','-out','ca.pem','-subj','/CN=Network Knight Private Lab CA','-addext','basicConstraints=critical,CA:TRUE','-addext','keyUsage=critical,keyCertSign,cRLSign'],
              ['req','-newkey','rsa:3072','-nodes','-keyout','server-key.pem','-out','server.csr','-subj','/CN='+args.hostname],
              ['x509','-req','-in','server.csr','-CA','ca.pem','-CAkey','ca-key.pem','-CAcreateserial','-out','server.pem','-days','180','-sha256','-extfile','server.ext']]
    for command in commands:subprocess.run([openssl,*command],cwd=out,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    for name in ('server-key.pem','ca-key.pem'):
        try:os.chmod(out/name,0o600)
        except OSError:pass
    print('Created lab TLS files in',out)
    print('Share only ca.pem with enrolled clients. Keep both private keys on this server. Certificates expire in 180 days.')


if __name__=='__main__':main()
