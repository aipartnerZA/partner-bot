#!/usr/bin/env python3
"""Insert a single gallery include in the apex TLS server; validate before reload."""
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

VHOST = Path('/etc/nginx/sites-available/aipartner.co.za.conf')
SNIPPET = Path('/root/apps/partner-bot/deploy/nginx-character-gallery.conf')
ZONES = Path('/etc/nginx/conf.d/partner-bot-gallery-zones.conf')
ZONES_SOURCE = SNIPPET.with_name('nginx-character-gallery-zones.conf')
ANCHOR = '    # Private SEO Release Guard lesson (independent of the marketing deploy).\n'
INCLUDE = f'    include {SNIPPET};\n\n'


def replace_vhost(content):
    with tempfile.NamedTemporaryFile(dir=VHOST.parent, delete=False) as temp:
        temp.write(content)
    path = Path(temp.name)
    try:
        shutil.copystat(VHOST, path)
        os.replace(path, VHOST)
    finally:
        path.unlink(missing_ok=True)


def main():
    original = VHOST.read_bytes()
    if original.count(ANCHOR.encode()) != 1 or INCLUDE.encode() in original or ZONES.exists():
        raise SystemExit('Refusing to modify an unexpected vhost or existing gallery')
    backups = Path('/root/backups')
    backups.mkdir(mode=0o700, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = backups / f'aipartner.co.za-pre-gallery-{stamp}.conf'
    shutil.copy2(VHOST, backup)
    try:
        shutil.copyfile(ZONES_SOURCE, ZONES)
        replace_vhost(original.replace(ANCHOR.encode(), (INCLUDE + ANCHOR).encode()))
        subprocess.run(['nginx', '-t'], check=True)
        subprocess.run(['systemctl', 'reload', 'nginx'], check=True)
    except BaseException:
        replace_vhost(original)
        ZONES.unlink(missing_ok=True)
        subprocess.run(['nginx', '-t'], check=True)
        subprocess.run(['systemctl', 'reload', 'nginx'], check=True)
        raise
    print(f'Vhost backup: {backup}')


if __name__ == '__main__':
    main()
