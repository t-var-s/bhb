"""Run Bloodbook against the local BHB server and two PHP development servers."""
import argparse
import contextlib
import csv
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import sqlite3
import statistics
import subprocess
import tempfile
import time
from urllib.parse import urlencode

HERE = Path(__file__).resolve().parent
APP = HERE / 'crud'
DB = 'sqlite/bloodbook.db'
SIDE = ('BHB', 'BHB-DP', 'PHP-1', 'PHP-8', 'PHP-8F')
FORM = {'name': 'Inês O\'Neil & <Luz>', 'email': 'ines@example.org',
        'company': 'Café "North"', 'phone': '+351 234 567 890'}
READS = {'CSS': '/style.css', 'list': '/', 'search': '/?q=Silva&sort=company',
         'detail': '/contact/?id=42', 'form': '/edit/', 'JSON': '/api/'}
WRITES = {'insert': '/edit/', 'update': '/edit/?id=42'}


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def seed(folder, rows):
    file = folder / DB
    file.parent.mkdir(parents=True, exist_ok=True)
    check(rows >= 0, 'row count must be nonnegative')
    check(not file.exists(), f'{file} already exists. Choose a new directory.')
    first = 'Ada Ana Anika Bea Cora Daniel Diana Eli Eva Hugo Inês Ivo Jo Leo Lia Lina Malik Marta Maya Miriam Noor Pedro Ravi Sara Tom Vera Yara'.split()
    last = 'Alves Bell Costa Cruz Dias Evans Flynn Gomes Hall Lima Lopes Martin Melo Moore Pinto Ramos Reed Reis Rocha Santos Silva Sousa Torres Vieira Woods Young'.split()
    studios = ['Acorn Press', 'Blue Oak', 'Coast & Co.', 'Évora Studio', 'Fig Tree', 'Grove',
               'Juniper', 'Lumen', 'Mosaic', 'Northwind', 'Orbit', 'Paper Kite', 'Studio 27']
    notes = ['Send a copy of the autumn catalogue.', 'Prefers a call before lunch.',
             'Met at the design fair in Porto.', 'Follow up about the workshop.',
             'Interested in the new paper samples.', 'Confirm delivery details by email.']
    with contextlib.closing(sqlite3.connect(file)) as db:
        db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA foreign_keys=ON;
            CREATE TABLE contacts(id INTEGER PRIMARY KEY, name TEXT NOT NULL, company TEXT NOT NULL,
                email TEXT NOT NULL, phone TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 0);
            CREATE INDEX by_name ON contacts(name, id);
            CREATE INDEX by_company ON contacts(company, name, id);
            CREATE TABLE notes(id INTEGER PRIMARY KEY, contact_id INTEGER NOT NULL REFERENCES contacts(id)
                ON DELETE CASCADE, body TEXT NOT NULL, UNIQUE(contact_id, body));
            CREATE INDEX by_contact ON notes(contact_id, id);
        """)
        with db:
            for i in range(1, rows + 1):
                name = f'{first[i % len(first)]} {last[(i * 11) % len(last)]}'
                email = f'{first[i % len(first)].lower().replace("ê", "e")}.{i}@example.org'
                db.execute('INSERT INTO contacts VALUES(?,?,?,?,?,0)',
                           (i, name, studios[i % len(studios)], email, f'+351 210 {i // 1000:03} {i % 1000:03}'))
                for j in range(1 + i % 3):
                    db.execute('INSERT INTO notes(contact_id,body) VALUES(?,?)', (i, notes[(i + j) % len(notes)]))


def fetch(port, path, data=None):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=15)
    try:
        if data is None:
            conn.request('GET', path)
        else:
            conn.request('POST', path, urlencode(data), {'Content-Type': 'application/x-www-form-urlencoded'})
        res = conn.getresponse()
        return res.status, res.getheader('Location'), res.read()
    finally:
        conn.close()


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


@contextlib.contextmanager
def serve(folder, side, binary):
    public = folder / 'public'
    shutil.copytree(APP / ('bhb' if side in ('BHB', 'BHB-DP') else 'php'), public)
    seed(folder / 'data', 10000)
    env = os.environ.copy()
    env.pop('PHP_CLI_SERVER_WORKERS', None)
    env.pop('BLOODBOOK_FULL_FLUSH', None)
    if side in ('BHB', 'BHB-DP'):
        cmd = [binary, 'serve', public, '--data', folder / 'data', '--port', '0']
        if side == 'BHB-DP':
            cmd.append('--database-processes')
    else:
        port = free_port()
        if side != 'PHP-1':
            env['PHP_CLI_SERVER_WORKERS'] = '8'
        if side == 'PHP-8F':
            env['BLOODBOOK_FULL_FLUSH'] = '1'
        cache_probe(public)
        cmd = ['php', '-d', 'opcache.enable_cli=1', '-d', 'opcache.file_update_protection=0',
               '-d', 'opcache.jit=disable', '-d', 'display_errors=0', '-S', f'127.0.0.1:{port}', '-t', public]
    log = folder / 'server.log'
    with log.open('wb') as stream:
        proc = subprocess.Popen(cmd, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=stream, start_new_session=True)
    try:
        for _ in range(300):
            check(proc.poll() is None, f'{side} exited: {log.read_text()[-800:]}')
            if side in ('BHB', 'BHB-DP'):
                match = re.search(rb'127\.0\.0\.1:(\d+)', log.read_bytes())
                if not match:
                    time.sleep(.01)
                    continue
                port = int(match[1])
            try:
                if fetch(port, '/style.css')[0] == 200:
                    break
            except OSError:
                pass
            time.sleep(.01)
        else:
            raise RuntimeError(f'{side} did not start')
        yield port, proc.pid, folder
    finally:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
        for group in subprocess.check_output(['ps', '-axo', 'pgid=,stat='], text=True).splitlines():
            pgid, status = group.split()
            if int(pgid) == proc.pid and not status.startswith('Z'):
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
                break


def cache_probe(public):
    (public / 'cache.php').write_text("""<?php
$s = opcache_get_status(true);
echo json_encode($s ? array_keys($s['scripts']) : []);
""")


def verify(servers, uncached=('BHB', 'BHB-DP')):
    def compare(path, status=200, data=None, location=None):
        replies = [fetch(port, path, data) for port, _, _ in servers.values()]
        for side, reply in zip(servers, replies):
            code, target, body = reply
            check((code, target) == (status, location),
                  f'{side} {path}: expected {status} {location}, got {code} {target} {body[:500]!r}')
            if body != replies[0][2]:
                at = next((i for i, pair in enumerate(zip(body, replies[0][2])) if pair[0] != pair[1]),
                          min(len(body), len(replies[0][2])))
                raise RuntimeError(f'{side} {path} differs at {at}: {body[at:at+100]!r} vs {replies[0][2][at:at+100]!r}')
        return replies[0][2]

    for path in [*READS.values(), '/?page=2&sort=recent', '/?sort=company', '/?q=none%3C%26',
                 '/api/?page=2&q=Silva', '/edit/?id=42']:
        compare(path)
    page = json.loads(compare('/api/'))
    check(page['total'] == 10000 and len(page['contacts']) == 50, 'wrong list size')
    found = json.loads(compare('/api/?q=Silva'))
    check(50 < found['total'] < 10000 and all('Silva' in row['name'] for row in found['contacts']), 'search failed')
    check(json.loads(compare('/api/?sort=recent&page=2'))['contacts'][0]['id'] == 9950, 'wrong order or offset')
    compare('/?q[]=bad', 400)
    compare('/edit/', 400, {'name[]': 'invalid'})
    compare('/?sort=bad')
    compare('/contact/?id=50000', 404)
    compare('/delete/?id=42', 405)
    invalid = compare('/edit/', 422, dict(FORM, email='invalid'))
    check(b'&lt;Luz&gt;' in invalid and b'value="invalid"' in invalid, 'invalid form lost or failed to escape input')
    detail = '/contact/?id=10001'
    compare('/edit/', 303, FORM, detail)
    check(b'&lt;Luz&gt;' in compare(detail), 'new contact missing')
    compare(detail, 422, {'body': ' '})
    compare(detail, 303, {'body': '<hello> & goodbye'}, detail)
    check(b'&lt;hello&gt; &amp; goodbye' in compare(detail), 'note missing')
    duplicate = compare(detail, 409, {'body': '  <hello> & goodbye  '})
    check(b'This note is already saved for this contact.' in duplicate and
          duplicate.count(b'<p class="note">') == 1 and b'  &lt;hello&gt; &amp; goodbye  ' in duplicate,
          'duplicate note was not rejected or lost the original input')
    compare('/edit/?id=10001', 422, dict(FORM, name=''))
    compare('/edit/?id=10001', 303, dict(FORM, name='Revised'), detail)
    check(b'Revised' in compare(detail), 'edit failed')
    compare('/delete/?id=10001', 303, {}, '/')
    compare(detail, 404)
    for _, _, folder in servers.values():
        with contextlib.closing(sqlite3.connect(folder / 'data' / DB)) as db:
            db.execute('ALTER TABLE notes RENAME TO offline')
    try:
        unavailable = compare('/contact/?id=42', 503)
        check(b'Please try again later' in unavailable, 'database failure did not show a useful message')
    finally:
        for _, _, folder in servers.values():
            with contextlib.closing(sqlite3.connect(folder / 'data' / DB)) as db:
                db.execute('ALTER TABLE offline RENAME TO notes')
    compare('/contact/?id=42')
    for side, (port, _, folder) in servers.items():
        integrity(folder, 0, 0)
        if side not in uncached:
            cached = {Path(p).resolve() for p in json.loads(fetch(port, '/cache.php')[2])}
            expected = {p.resolve() for p in (folder / 'public').rglob('*.php') if p.name != 'cache.php'}
            check(expected <= cached, f'{side} OPcache missing {expected - cached}')
            print(f'{side} cached {len(expected)} application files', flush=True)


def integrity(folder, inserts, updates):
    with contextlib.closing(sqlite3.connect(folder / 'data' / DB)) as db:
        check(db.execute('PRAGMA integrity_check').fetchall() == [('ok',)], f'{folder} integrity failure')
        check(not db.execute('PRAGMA foreign_key_check').fetchall(), f'{folder} foreign key failure')
        check(db.execute('SELECT count(*) FROM contacts').fetchone()[0] == 10000 + inserts, 'insert count differs')
        check(db.execute('SELECT revision FROM contacts WHERE id=42').fetchone()[0] == updates, 'update count differs')
        check(db.execute('SELECT count(*) FROM notes WHERE contact_id=10001').fetchone()[0] == 0, 'orphan note')


def memory(pid, exclude=None):
    lines = subprocess.check_output(['ps', '-axo', 'pid=,ppid=,rss=,comm='], text=True).splitlines()
    processes = {}
    for row in lines:
        child, parent, rss, *command = row.split(maxsplit=3)
        ignored = exclude and command and command[0].rpartition('/')[2] == exclude
        processes[int(child)] = int(parent), 0 if ignored else int(rss)
    family = {pid}
    while True:
        children = {p for p, (parent, _) in processes.items() if parent in family}
        if children <= family:
            return sum(rss for p, (_, rss) in processes.items() if p in family) / 1024
        family |= children


def trial(server, name, path, concurrency, n, post, sample=memory):
    port, pid, folder = server
    csvfile = folder / 'latency.csv'
    cmd = ['ab', '-q', '-s', '15', '-n', str(n), '-c', str(concurrency), '-e', csvfile]
    if name in WRITES:
        cmd += ['-v', '3', '-p', post, '-T', 'application/x-www-form-urlencoded']
    with subprocess.Popen([*cmd, f'http://127.0.0.1:{port}{path}'], stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True) as proc:
        peak = 0
        try:
            while True:
                peak = max(peak, sample(pid))
                try:
                    output = proc.communicate(timeout=.015)[0]
                    break
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if proc.poll() is None:
                proc.kill()
    check(proc.returncode == 0, output[-1000:])

    def field(label, default=None):
        hit = re.search('^' + label + r':\s+([\d.]+)', output, re.M)
        if not hit and default is None:
            raise RuntimeError(output[-1000:])
        return float(hit[1]) if hit else default

    check(field('Complete requests') == n, 'incomplete ab run')
    failed = int(field('Failed requests'))
    if name in WRITES:
        redirects = len(re.findall(r'^HTTP/1\.[01] 303 ', output, re.M))
        errors = max(failed, n - redirects)
    else:
        errors = int(failed + field('Non-2xx responses', 0))
    with csvfile.open() as f:
        points = list(csv.reader(f))[1:]
    ms = {int(float(p)): float(t) for p, t in points}
    return field('Requests per second'), ms[50], ms[95], errors, peak


def benchmark(root, args):
    with contextlib.ExitStack() as stack:
        servers = {s: stack.enter_context(serve(root / s, s, args.bhb)) for s in SIDE}
        verify(servers)
        print('Read bodies, validation, 303 redirects, duplicate notes, database failure and integrity checks passed.', flush=True)
        if args.verify:
            return
        measure(root, args, servers, {}, memory)


def measure(root, args, servers, extra, sample):
    post = root / 'form.txt'
    post.write_text(urlencode(FORM))
    print('page      c server       n  mean r/s    sd       min–max     p50 ms  p95 ms errors peak MiB')
    totals = {s: dict.fromkeys(WRITES, 0) for s in servers}
    failures = 0
    for name, path in (extra | READS | WRITES).items():
        for concurrency in (1, 8):
            base = {'search': 80, 'insert': 112, 'update': 112, 'CSS': 1200}.get(name, 320)
            n = max(64, round(base * args.scale))
            sides = tuple(servers) if name in WRITES else tuple(s for s in servers if s != 'PHP-8F')
            samples = {s: [] for s in sides}
            for i in range(args.repeat):
                start = i % len(sides)
                for side in sides[start:] + sides[:start]:
                    samples[side].append(trial(servers[side], name, path, concurrency, n, post, sample))
            for side, runs in samples.items():
                rates, median, p95, errors, rss = zip(*runs)
                check(all(0 <= m <= p <= 15000 for m, p in zip(median, p95)), f'{side} invalid ab percentiles')
                failures += sum(errors)
                if name in WRITES:
                    totals[side][name] += n * args.repeat - sum(errors)
                sd = statistics.stdev(rates) if len(rates) > 1 else 0
                print(f'{name:8} {concurrency:2} {side:8} {n:5} {statistics.mean(rates):9.1f} {sd:7.1f}'
                      f' {min(rates):7.1f}–{max(rates):7.1f} {statistics.median(median):7.1f}'
                      f' {statistics.median(p95):7.1f} {sum(errors):5} {max(rss):8.1f}', flush=True)
        for side, (_, _, folder) in servers.items():
            integrity(folder, totals[side]['insert'], totals[side]['update'])
    print('All integrity, foreign key and committed write counts passed.')
    check(not failures, f'{failures} unsuccessful requests')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bhb', type=Path, default=HERE.parent / 'build/bhb')
    parser.add_argument('--seed', type=Path, help='only create a new Bloodbook database in this directory')
    parser.add_argument('--rows', type=int, default=10000)
    parser.add_argument('--repeat', type=int, default=3)
    parser.add_argument('--scale', type=int, default=1, help='multiply request counts')
    parser.add_argument('--verify', action='store_true', help='only run parity and CRUD checks')
    args = parser.parse_args()
    if args.seed:
        seed(args.seed, args.rows)
        return
    if args.scale < 1 or args.repeat < 3:
        parser.error('scale must be positive and repeat at least three')
    args.bhb = args.bhb.resolve()
    with tempfile.TemporaryDirectory(prefix='bloodbook-') as tmp:
        benchmark(Path(tmp), args)


if __name__ == '__main__':
    main()
