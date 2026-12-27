# SPDX-License-Identifier: Apache-2.0
"""One installation per local Compose project. Never reuse an external realm."""
import json
import os
from pathlib import Path
import secrets
import ssl
import subprocess
import sys
import time
import urllib.request
import uuid

IDENTITY = Path('/identity')
SEED = Path('/seed')
REALM = 'karabakom-demo'
SUBJECTS = ('explorer', 'operator')


def certificate(directory, host):
    subprocess.run(['openssl', 'req', '-newkey', 'rsa:3072', '-nodes', '-x509',
                    '-days', '365', '-subj', '/CN=localhost', '-addext',
                    'subjectAltName=DNS:localhost,DNS:' + host + ',IP:127.0.0.1',
                    '-addext', 'basicConstraints=critical,CA:FALSE',
                    '-addext', 'keyUsage=critical,digitalSignature,keyEncipherment',
                    '-addext', 'extendedKeyUsage=serverAuth', '-keyout', 'private.pem',
                    '-out', 'cert.pem'], cwd=directory, check=True, stderr=subprocess.DEVNULL)


def policy(ids):
    # Local, issuer-qualified identities. No wildcard or publication privileges.
    return f"""  persistence: {{version: 1, type: tdb2, directory: db}}
  runtime: {{version: 1, enabled: true}}
  discovery: {{version: 1, enabled: true}}
  mcp: {{version: 1, enabled: true, bind: 0.0.0.0, port: 8553, endpoint: /mcp, resource-uri: https://localhost:8553/mcp}}
  security:
    version: 1
    authentication:
      type: oauth2-jwt
      issuer-uri: https://localhost:9443/realms/{REALM}
      audience: karabakom
      principal-claim: client_id
      jwks-file: public-keys.json
      web-public-client-id: karabakom-studio-web
      provider-display-name: Local Keycloak
      required-scopes: [openid]
    authorization:
      providers: {{}}
      human-operators:
        '{ids['operator']}': {{permissions: ['registry:read'], resources: ['urn:demo:factory']}}
      human-consumers:
        '{ids['explorer']}': {{enabled: true, permissions: ['concepts:read', 'discovery:read'], resources: ['urn:demo:factory']}}
        '{ids['operator']}': {{enabled: true, permissions: ['concepts:read', 'discovery:read'], resources: ['urn:demo:factory']}}
"""


def prepare():
    marker = SEED / 'id'
    if marker.is_file():
        if marker.read_bytes() != (IDENTITY / 'id').read_bytes():
            raise SystemExit('Mismatched demo volumes')
        print('Reusing the local demo. Existing passwords are unchanged.')
        return
    if any(SEED.iterdir()) or any(IDENTITY.iterdir()):
        raise SystemExit('Incomplete demo volumes. Refusing to replace existing data.')
    realm = json.loads(Path('/realm.json').read_text())
    web, = [c for c in realm['clients'] if c['clientId'] == 'karabakom-studio-web']
    web.update(redirectUris=['https://localhost:8443/studio/auth.html'],
               webOrigins=['https://localhost:8443'])
    realm.update(clients=[web], users=[])
    if realm['realm'] != REALM or not web['publicClient'] or web['directAccessGrantsEnabled']:
        raise SystemExit('Unexpected demo client')
    ids = {user: str(uuid.uuid4()) for user in SUBJECTS}
    passwords = {user: secrets.token_urlsafe(18) for user in SUBJECTS}
    for user in SUBJECTS:
        realm['users'].append(dict(id=ids[user], username=user, firstName=user.title(),
                                   lastName='Demo', email=user+'@example.invalid', emailVerified=True,
                                   enabled=True, credentials=[dict(type='password', temporary=False,
                                                                   value=passwords[user])]))
    certificate(IDENTITY, 'keycloak')
    certificate(SEED, 'karabakom')
    (SEED / 'password').write_text(secrets.token_hex(32))
    subprocess.run(['openssl', 'pkcs12', '-export', '-in', 'cert.pem', '-inkey', 'private.pem',
                    '-out', 'server.p12', '-passout', 'file:password'], cwd=SEED, check=True)
    (SEED / 'private.pem').unlink()
    (SEED / 'policy').write_text(policy(ids))
    (IDENTITY / 'import').mkdir()
    (IDENTITY / 'import' / (REALM+'-realm.json')).write_text(json.dumps(realm))
    installation = str(uuid.uuid4())
    (IDENTITY / 'id').write_text(installation)
    marker.write_text(installation)
    for root, uid in [(IDENTITY, 1000), (SEED, 10001)]:
        for path in [root, *root.rglob('*')]:
            path.chmod(0o700 if path.is_dir() else 0o600)
            os.chown(path, uid, uid)
    print('Local demo only. Never share these logs. https://localhost:8443/studio/')
    for user, password in passwords.items():
        print(f'Keycloak demo | {user} | {password}')


def configure():
    context = ssl.create_default_context(cafile=str(IDENTITY / 'cert.pem'))
    url = f'https://keycloak:8443/realms/{REALM}/protocol/openid-connect/certs'
    deadline = time.monotonic() + 180
    while True:
        try:
            with urllib.request.urlopen(url, context=context, timeout=5) as response:
                keys = json.load(response)['keys']
            break
        except OSError:
            if time.monotonic() >= deadline:
                raise SystemExit('Local Keycloak did not become ready')
            time.sleep(2)
    fields = ('kid', 'kty', 'alg', 'use', 'n', 'e')
    public = [{f: key[f] for f in fields} for key in keys
              if (key.get('kty'), key.get('alg'), key.get('use')) == ('RSA', 'RS256', 'sig')]
    if not public:
        raise SystemExit('Missing Keycloak signing key')
    target = SEED / 'jwks'
    if target.exists():
        if json.loads(target.read_text())['keys'] != public:
            raise SystemExit('Unexpected issuer key change')
    else:
        tmp = SEED / 'jwks.tmp'
        tmp.write_text(json.dumps({'keys': public}))
        os.chown(tmp, 10001, 10001)
        tmp.replace(target)
    (IDENTITY / 'import' / (REALM+'-realm.json')).unlink(missing_ok=True)
    print('Studio issuer ready. Use docker compose logs prepare for initial demo credentials.')


if __name__ == '__main__':
    os.umask(0o077)
    {'prepare': prepare, 'configure': configure}[sys.argv[1]]()
