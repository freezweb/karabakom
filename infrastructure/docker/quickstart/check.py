# SPDX-License-Identifier: Apache-2.0
"""Check the real local stack without exporting credentials to CI logs."""
import json
from pathlib import Path
import ssl
import subprocess
import tempfile
import time
import urllib.request


def compose(*args):
    return subprocess.check_output(['docker','compose',*args], text=True)


def ready():
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        cid = compose('ps','-q','karabakom').strip()
        if cid and subprocess.check_output(['docker','inspect','--format','{{.State.Health.Status}}',cid],
                                           text=True).strip() == 'healthy':
            return
        time.sleep(4)
    raise SystemExit('Server did not become healthy')


def main():
    ready()
    with tempfile.TemporaryDirectory() as work:
        cert = Path(work) / 'server.pem'
        compose('cp','karabakom:/seed/cert.pem',str(cert))
        context = ssl.create_default_context(cafile=str(cert))

        def get(path):
            with urllib.request.urlopen('https://localhost:8443'+path, context=context, timeout=15) as r:
                return r.read()
        assert b'flutter_bootstrap.js' in get('/studio/')
        assert json.loads(get('/api/v1/auth/configuration'))['issuer'] == 'https://localhost:9443/realms/karabakom-demo'
        assert json.loads(get('/.well-known/karabakom'))['version'] == '1'
        def passwords():
            return [line for line in compose('logs','--no-log-prefix','prepare').splitlines()
                    if line.startswith('Keycloak demo |')]
        original = passwords()
        assert len(original) == 2 and len({line.split(' | ')[2] for line in original}) == 2
        compose('up','-d')
        ready()
        assert passwords() == original
        assert get('/studio/')
        print('Studio, discovery, issuer and restart checks passed')


if __name__ == '__main__':
    main()
