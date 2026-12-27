# SPDX-License-Identifier: Apache-2.0
"""Check the real local stack without exporting credentials to CI logs."""
from base64 import urlsafe_b64encode
from hashlib import sha256
from html.parser import HTMLParser
import json
import secrets
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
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
        if not cid:
            raise SystemExit('Server exited before readiness')
        if subprocess.check_output(['docker','inspect','--format','{{.State.Health.Status}}',cid],
                                           text=True).strip() == 'healthy':
            return
        time.sleep(4)
    raise SystemExit('Server did not become healthy')


class LoginForm(HTMLParser):
    action = None

    def handle_starttag(self, tag, attrs):
        if tag == 'form' and dict(attrs).get('id') == 'kc-form-login':
            self.action = dict(attrs)['action']


class StopCallback(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def sign_in(context, credentials):
    client = 'karabakom-studio-web'
    callback = 'https://localhost:8443/studio/auth.html'
    issuer = 'https://localhost:9443/realms/karabakom-demo/protocol/openid-connect/'
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=context),
                                         urllib.request.HTTPCookieProcessor(), StopCallback())
    verifier = secrets.token_urlsafe(48)
    challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip('=')
    state = secrets.token_hex(16)
    query = urlencode(dict(client_id=client, redirect_uri=callback, response_type='code',
                           scope='openid', state=state, code_challenge_method='S256',
                           code_challenge=challenge))
    form = LoginForm()
    with opener.open(issuer+'auth?'+query, timeout=15) as page:
        form.feed(page.read().decode())
    assert form.action and form.action.startswith('https://localhost:9443/realms/karabakom-demo/')
    user, password = credentials
    try:
        opener.open(form.action, urlencode(dict(username=user, password=password)).encode(), timeout=15)
    except HTTPError as redirect:
        assert redirect.code in (302, 303)
        location = redirect.headers['Location']
    else:
        raise AssertionError('No login redirect')
    assert location.startswith(callback+'?')
    fields = parse_qs(urlsplit(location).query)
    assert fields['state'] == [state]
    body = urlencode(dict(grant_type='authorization_code', client_id=client, code=fields['code'][0],
                          code_verifier=verifier, redirect_uri=callback)).encode()
    with opener.open(issuer+'token', body, timeout=15) as token:
        access = json.load(token)['access_token']
    request = urllib.request.Request('https://localhost:8443/api/v1/auth/session',
                                     headers={'Authorization': 'Bearer '+access})
    with opener.open(request, timeout=15) as response:
        session = json.load(response)
    assert session['state'] == 'ACTIVE'
    assert session['registryRead'] == (user == 'operator')
    assert {'concepts:read', 'discovery:read'} <= set(session['effectivePermissions'])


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
        kc = Path(work) / 'kc.pem'
        compose('cp','keycloak:/opt/keycloak/data/cert.pem',str(kc))
        context.load_verify_locations(cafile=str(kc))
        for line in original:
            sign_in(context, line.split(' | ')[1:])
        compose('stop','karabakom','keycloak')
        compose('up','-d')
        ready()
        assert passwords() == original
        assert get('/studio/')
        for line in original:
            sign_in(context, line.split(' | ')[1:])
        print('Studio, discovery, issuer and restart checks passed')


if __name__ == '__main__':
    main()
