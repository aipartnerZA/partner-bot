#!/usr/bin/env python3
"""Verify live TLS, rate limits and scoped Fail2Ban enforcement on this VPS."""
import collections
from datetime import datetime
from http.client import HTTPSConnection
from pathlib import Path
import secrets
import socket
import subprocess
import time

HOST = 'aipartner.co.za'
JAIL = 'partner-bot-starter'
LOG = Path(f'/var/log/nginx/{JAIL}.access.log')
BAN = Path(f'/etc/nginx/{JAIL}-bans.map')


def request(method, path, source='127.0.0.2'):
    with Connection(source) as conn:
        conn.request(method, path)
        response = conn.getresponse()
        response.read()
        return response.status, dict((key.lower(), value) for key, value in response.getheaders())


class Connection(HTTPSConnection):
    def __init__(self, source):
        super().__init__(HOST, timeout=5, source_address=(source, 0))
        self._create_connection = lambda addr, *args: socket.create_connection(('127.0.0.1', addr[1]), *args)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def f2b(*args):
    return subprocess.check_output(['fail2ban-client', *args], text=True).strip()


def await_result(predicate, message, seconds=12):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.3)
    raise AssertionError(message)


def main():
    assert f2b('get', JAIL, 'maxretry') == '8'
    assert f2b('get', JAIL, 'findtime') == '300'
    assert f2b('get', JAIL, 'bantime') == '3600'
    status, headers = request('HEAD', '/bots/')
    assert status == 200 and "connect-src 'none'" in headers['content-security-policy']
    assert headers['x-frame-options'] == 'DENY' and headers['x-content-type-options'] == 'nosniff'
    assert 'noindex' in headers['x-robots-tag'] and 'no-store' in headers['cache-control']
    for path in ('/bots/api', '/bots/.env', '/bots/.git/config', '/bots/node_modules/three/package.json'):
        assert request('HEAD', path)[0] == 404, path
    status, headers = request('POST', '/bots/')
    assert status == 405 and headers['allow'] == 'GET, HEAD'
    print('PASS static surface, headers, write-method refusal and absent backend/config routes', flush=True)

    with Connection('127.0.0.3') as conn:
        statuses = collections.Counter()
        for _ in range(33):
            conn.request('HEAD', '/bots/starter-still.webp')
            res = conn.getresponse()
            res.read()
            statuses[res.status] += 1
        assert statuses[200] and statuses[429] and set(statuses) == {200, 429}, statuses
    print(f'PASS per-client rate limiting: {dict(statuses)}', flush=True)

    # Feed controlled TEST-NET log fixtures to the real jail; no external request or affected visitor.
    below = f'203.0.113.{secrets.randbelow(250) + 1}'
    rejected = f'2001:db8::{secrets.randbelow(0xffff) + 1:x}'
    fixtures = {below: (7, '405 - -'), rejected: (8, '429 REJECTED -')}
    assert all(ip not in BAN.read_text() for ip in fixtures)
    try:
        now = datetime.now().astimezone().strftime('%d/%b/%Y:%H:%M:%S %z')
        with LOG.open('a') as f:
            for ip, (count, rejection) in fixtures.items():
                f.write(f'{ip} [{now}] {rejection}\n' * count)
            f.write(f'{below} [{now}] 404 PASSED PASSED\n')
        await_result(lambda: f'{rejected} 1;' in BAN.read_text().splitlines(), 'Automatic fixture ban did not populate Nginx geo list')
        subprocess.run(['nginx', '-t'], check=True)
        assert below not in BAN.read_text(), 'Seven rejections plus an ordinary 404 must not trigger a ban'
        print('PASS automatic 8-hit ban, with ordinary 404 excluded', flush=True)
    finally:
        for ip in fixtures:
            if ip in BAN.read_text():
                f2b('set', JAIL, 'unbanip', ip)
    ip = '127.0.0.2'
    assert ip not in BAN.read_text()
    try:
        f2b('set', JAIL, 'banip', ip)
        await_result(lambda: request('HEAD', '/bots/')[0] == 403, 'Nginx did not enforce temporary loopback ban')
        assert request('HEAD', '/')[0] == 200
        assert request('HEAD', '/bot/gallery/')[0] == 401
        assert request('HEAD', '/bots/', '127.0.0.4')[0] == 200
        print('PASS Nginx denies the banned IP only on /bots/; site, gallery and other IP stay reachable', flush=True)
    finally:
        if ip in BAN.read_text():
            f2b('set', JAIL, 'unbanip', ip)
    await_result(lambda: request('HEAD', '/bots/')[0] == 200, 'Temporary loopback unban did not take effect')
    print('PASS temporary ban removed and access restored')


if __name__ == '__main__':
    main()
