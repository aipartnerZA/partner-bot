#!/usr/bin/env python3
"""First install on the shared aipartner.co.za Nginx VPS; no SSH/UFW changes."""
import argparse
import datetime as dt
import ipaddress
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time


jail = 'partner-bot-starter'
repo = Path(__file__).resolve().parent.parent
vhost = Path('/etc/nginx/sites-enabled/aipartner.co.za.conf').resolve(strict=True)
root = Path('/srv/partner-bot-starter')
log = Path(f'/var/log/nginx/{jail}.access.log')
base = 'https://aipartner.co.za'


def run(*args, **kw):
    return subprocess.run(args, check=True, text=True, **kw)


def request(path):
    return run('curl', '-sS', '--max-time', '5', '--resolve', 'aipartner.co.za:443:127.0.0.1',
               '-o', '/dev/null', '-w', '%{http_code}', base + path, capture_output=True).stdout


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.' + path.name, delete=False) as f:
        tmp = Path(f.name)
        f.write(data)
    try:
        tmp.chmod(0o644)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cloudflare_ipv4', type=Path)
    parser.add_argument('cloudflare_ipv6', type=Path)
    args = parser.parse_args()
    assert os.geteuid() == 0, 'Run as the local operator'
    ranges = []
    for source, version in ((args.cloudflare_ipv4, 4), (args.cloudflare_ipv6, 6)):
        networks = [ipaddress.ip_network(s) for s in source.read_text().split()]
        assert networks and all(n.version == version and n.is_global and n.prefixlen >= (12 if version == 4 else 24)
                                for n in networks), 'Unexpected Cloudflare range list'
        ranges.extend(networks)
    known = Path('/etc/nginx/conf.d/cloudflare-realip.conf').read_text()
    known = {ipaddress.ip_network(s) for s in re.findall(r'^set_real_ip_from\s+([^;]+);', known, re.M)}
    assert known and known.issubset(ranges) and len(set(ranges)) == len(ranges), 'Official ranges must contain the live trust set'

    configs = {
        Path(f'/etc/nginx/{jail}-bans.map'): b'',
        Path('/etc/nginx/conf.d/partner-bot-starter-http.conf'): (repo / 'deploy/nginx-starter-companion-http.conf').read_bytes(),
        Path('/etc/nginx/snippets/partner-bot-starter.conf'): (repo / 'deploy/nginx-starter-companion.conf').read_bytes(),
        Path('/etc/nginx/snippets/aipartner-apex-cloudflare-realip.conf'): (
            '# Official Cloudflare ranges verified at install; scoped to the apex TLS vhost.\n'
            + ''.join(f'set_real_ip_from {network};\n' for network in ranges)
            + 'real_ip_header CF-Connecting-IP;\nreal_ip_recursive on;\n').encode(),
        Path(f'/etc/fail2ban/action.d/{jail}-nginx.conf'): (repo / 'deploy/fail2ban-partner-bot-starter-action.conf').read_bytes(),
        Path(f'/etc/fail2ban/filter.d/{jail}.conf'): (repo / 'deploy/fail2ban-partner-bot-starter-filter.conf').read_bytes(),
        Path(f'/etc/fail2ban/jail.d/{jail}.local'): (repo / 'deploy/fail2ban-partner-bot-starter-jail.local').read_bytes().replace(
            b'ignoreip = 127.0.0.1/8 ::1\n', ('ignoreip = 127.0.0.1/8 ::1 ' + ' '.join(map(str, ranges)) + '\n').encode()),
    }
    assert all(not p.exists() and not p.is_symlink() for p in (*configs, root / 'current', log)), 'First install only; existing deployment left unchanged'
    original = vhost.read_bytes()
    anchor = b'    include /root/apps/partner-bot/deploy/nginx-character-gallery.conf;\n'
    assert original.count(anchor) == 1, 'Could not identify the shared apex TLS vhost'
    amended = original.replace(anchor, anchor + b'    include /etc/nginx/snippets/aipartner-apex-cloudflare-realip.conf;\n'
                               b'    include /etc/nginx/snippets/partner-bot-starter.conf;\n')
    assert request('/bots/') == '404' and request('/bot/gallery/') == '401', 'Unexpected pre-deploy origin status'
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = Path(f'/root/backups/{jail}-{stamp}')
    backup.mkdir(mode=0o700, parents=True)
    shutil.copy2(vhost, backup / vhost.name)
    release = root / 'releases' / stamp
    release.mkdir(mode=0o755, parents=True)
    run('bash', str(repo / 'deploy/build-starter-companion.sh'), str(release / 'bots'))
    files = sorted(p.relative_to(release) for p in (release / 'bots').rglob('*') if p.is_file())
    for file in files:
        run('runuser', '-u', 'www-data', '--', 'test', '-r', str(release / file))
    with (backup / 'release.sha256').open('w') as output:
        run('sha256sum', *map(str, files), cwd=release, stdout=output)

    created = []
    changed_vhost = activated_jail = reloaded_nginx = created_log = False
    try:
        assert vhost.read_bytes() == original, 'Vhost changed during staging'
        (root / 'current').symlink_to(release)
        log.touch(mode=0o640, exist_ok=False)
        created_log = True
        shutil.chown(log, user='www-data', group='adm')
        for path, data in configs.items():
            atomic(path, data)
            created.append(path)
        atomic(vhost, amended)
        changed_vhost = True
        run('nginx', '-t')
        run('fail2ban-client', '-t')
        activated_jail = True
        # A named reload works only for an already-loaded jail. A plain
        # reload adds new jails without restarting or unbanning existing ones.
        run('fail2ban-client', 'reload')
        run('fail2ban-client', 'status', jail)
        run('systemctl', 'reload', 'nginx')
        reloaded_nginx = True
        for _ in range(12):
            if request('/bots/') == '200':
                break
            time.sleep(.25)
        else:
            raise RuntimeError('New document did not serve on the origin')
        assert request('/') == '200' and request('/bot/gallery/') == '401', 'Shared vhost regression'
    except BaseException:
        if activated_jail:
            subprocess.run(['fail2ban-client', 'stop', jail], check=False)
        if changed_vhost:
            atomic(vhost, original)
        for path in reversed(created):
            path.unlink(missing_ok=True)
        if reloaded_nginx:
            run('nginx', '-t')
            run('systemctl', 'reload', 'nginx')
        (root / 'current').unlink(missing_ok=True)
        if created_log and log.exists():
            shutil.move(log, backup / log.name)
        raise
    print(f'LIVE_RELEASE={release}\nROLLBACK_BACKUP={backup}')


if __name__ == '__main__':
    main()
