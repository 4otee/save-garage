import base64
import http.client
import json
import ssl
from urllib.parse import urlsplit
from .common import ToolError

_CHROME_SESSION = {}

def set_chrome_session(xuid, gamertag, uhs, xsts_token):
    _CHROME_SESSION.clear()
    _CHROME_SESSION.update({
        'xuid': str(xuid),
        'gamertag': str(gamertag or ''),
        'uhs': str(uhs),
        'xsts_token': str(xsts_token),
        'server_profile_verified': True,
    })

def get_chrome_session():
    return dict(_CHROME_SESSION) if _CHROME_SESSION.get('xsts_token') else None

class ChromeBroker:
    def __init__(self, target=None):
        sess = get_chrome_session()
        if not sess:
            raise ToolError('Chrome Xbox session not connected yet — sign into xbox.com in Chrome first.')
        self.state = dict(sess)
        self.target = {'xuid': (target or {}).get('xuid') or sess['xuid']}
        self.stream = True
        self.dropped = False

    def close(self):
        self.stream = None

    def drop(self):
        self.dropped = True
        self.stream = None

    def restart(self):
        sess = get_chrome_session()
        if not sess:
            raise ToolError('Chrome Xbox session expired — refresh xbox.com in Chrome.')
        self.state = dict(sess)
        self.dropped = False
        self.stream = True

    def exchange(self, command):
        if self.dropped or not self.stream:
            raise ToolError('Native broker connection is closed')
        if command.get('command') != 'http':
            raise ToolError(f"Unsupported command: {command.get('command')}")
        url = command['url']
        parts = urlsplit(url)
        if parts.scheme != 'https' or not parts.hostname.endswith('xboxlive.com'):
            raise ToolError(f"Blocked host: {parts.hostname}")
        headers = dict(command.get('headers') or {})
        headers['Authorization'] = f"XBL3.0 x={self.state['uhs']};{self.state['xsts_token']}"
        body = base64.b64decode(command['body_base64']) if command.get('body_base64') else None
        path = parts.path + (f"?{parts.query}" if parts.query else '')
        ctx = ssl.create_default_context()
        conn = http.client.HTTPSConnection(parts.hostname, parts.port or 443, context=ctx, timeout=30)
        try:
            conn.request(command.get('method', 'GET'), path, body=body, headers=headers)
            resp = conn.getresponse()
            raw = resp.read()
            resp_headers = {k.lower(): v for k, v in resp.getheaders()}
            return {
                'status': resp.status,
                'headers': resp_headers,
                'body_base64': base64.b64encode(raw).decode('ascii'),
            }
        finally:
            conn.close()
