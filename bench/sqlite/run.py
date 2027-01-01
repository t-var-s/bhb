"""From a BHB checkout set up with bin/setup --source, run uv run bench/sqlite/run.py.

Requires Python 3.11+, the normal build tools and network access to GitHub for v0.0.28.
Both workers build in temporary packages. No BHB binary or server is involved.
"""
import argparse
import hashlib
import os
from pathlib import Path
import platform
import resource
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
import crud

INSERT = 'INSERT INTO contacts (name, company, email, phone) VALUES (?, ?, ?, ?)'
VALUES = ('Ana Silva', 'Orbit', 'ana@example.org', '123')
WHERE = ' WHERE instr(lower(name), lower(?)) > 0 OR instr(lower(company), lower(?)) > 0'
QUERIES = {
    'search': ('SELECT id, name, company, email, phone FROM contacts' + WHERE +
               ' ORDER BY company, name, id LIMIT ? OFFSET ?', ('Silva', 'Silva', 50, 0)),
    'count': ('SELECT count(*) AS total FROM contacts' + WHERE, ('Silva', 'Silva')),
    'scan': ('SELECT sum(id + revision) FROM contacts', ()),
}
REPO = 'https://github.com/anomalyco/blood'
REVISION = 'c3b7430d145ebedb7248e0b92a86780d14c8c211'


def release(folder):
    system = {'Darwin': 'macos', 'Linux': 'linux'}[platform.system()]
    arch = platform.machine().replace('aarch64', 'arm64')
    archive = f'blood-0.0.28-{system}-{arch}.tar.gz'
    for name in ('SHA256SUMS.txt', archive):
        subprocess.run(['curl', '-fsSL', f'{REPO}/releases/download/v0.0.28/{name}',
                        '-o', folder / name], check=True)
    lines = (folder / 'SHA256SUMS.txt').read_text().splitlines()
    sums = {name: digest for digest, name in map(str.split, lines)}
    if hashlib.sha256((folder / archive).read_bytes()).hexdigest() != sums[archive]:
        raise RuntimeError(f'bad checksum for {archive}')
    compiler = folder / 'toolchain/v0.0.28'
    compiler.mkdir(parents=True)
    subprocess.run(['tar', '-xzf', folder / archive, '-C', compiler], check=True)
    repo = folder / 'vendor/blood.git'
    subprocess.run(['git', 'clone', '--quiet', '--bare', '--depth=1', '-b', 'v0.0.28',
                    REPO + '.git', repo], check=True)
    if subprocess.check_output(['git', '-C', repo, 'rev-parse', 'HEAD'], text=True).strip() != REVISION:
        raise RuntimeError('unexpected v0.0.28 source commit')
    (folder / 'bin').mkdir()
    shutil.copy(ROOT / 'bin/blood', folder / 'bin/blood')
    (folder / 'toolchain.yaml').write_text('version: 0.0.28\n')
    return folder / 'bin/blood'


def build(folder, version):
    folder.mkdir()
    if version != '0.0.28' and not (ROOT / 'vendor/blood.git').is_dir():
        raise RuntimeError('run bin/setup --source first')
    manifest = (HERE / 'package.blood').read_text()
    compiler = ROOT / 'bin/blood'
    if version == '0.0.28':
        compiler = release(folder)
    (folder / 'package.blood').write_text(manifest)
    (folder / 'src').mkdir()
    for name in ('write.blood', 'scan.blood'):
        shutil.copy(HERE / name, folder / 'src')
    env = dict(os.environ, BHB_CACHE_DIR=str(folder.parent / f'cache-{version}'), BHB_UPGRADE='1')
    subprocess.run([compiler, 'pkg', 'lock'], cwd=folder, env=env, check=True)
    if f'refs/tags/v{version}' not in (folder / 'package.lock').read_text():
        raise RuntimeError(f'expected bsqlite v{version}')
    env.pop('BHB_UPGRADE')
    subprocess.run([compiler, 'build', '--release', '-o', 'worker'], cwd=folder, env=env, check=True)
    return folder / 'worker'


def sqlite_worker(mode, path, n):
    batch = n if mode == 'keep' else 1
    totals = [0] * 5
    retries = 0
    print('ready', flush=True)
    sys.stdin.read()
    cpu = time.process_time_ns()
    for _ in range(n // batch):
        start = time.monotonic_ns()
        while True:
            try:
                db = sqlite3.connect(path, timeout=5, isolation_level=None, cached_statements=0)
                break
            except sqlite3.OperationalError as error:
                if error.sqlite_errorcode != sqlite3.SQLITE_BUSY or time.monotonic_ns() - start >= 5_000_000_000:
                    raise
                retries += 1
                time.sleep(.002)
        db.executescript('PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON; PRAGMA synchronous=FULL;'
                         'PRAGMA wal_autocheckpoint=1000; PRAGMA fullfsync=OFF; PRAGMA checkpoint_fullfsync=ON')
        totals[0] += time.monotonic_ns() - start
        for _ in range(batch):
            start = time.monotonic_ns()
            db.execute('BEGIN IMMEDIATE')
            begun = time.monotonic_ns()
            db.execute(INSERT, VALUES)
            written = time.monotonic_ns()
            db.execute('COMMIT')
            totals[3] += time.monotonic_ns() - written
            totals[1] += begun - start
            totals[2] += written - begun
        start = time.monotonic_ns()
        db.close()
        totals[4] += time.monotonic_ns() - start
    print(*totals, retries, time.process_time_ns() - cpu, flush=True)


def child_cpu():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


def writes(seed, binary, mode, workers, n):
    with tempfile.TemporaryDirectory(dir=seed.parent) as tmp:
        path = shutil.copy(seed, tmp)
        command = [binary] if binary else [sys.executable, __file__, '--worker']
        cpu = child_cpu()
        children = []
        try:
            for _ in range(workers):
                children.append(subprocess.Popen([*command, mode, path, str(n), INSERT],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True))
            for child in children:
                if child.stdout.readline().strip() != 'ready':
                    raise RuntimeError('worker failed to start')
            start = time.monotonic()
            for child in children:
                child.stdin.close()
            results = [child.stdout.readline() for child in children]
            elapsed = time.monotonic() - start
            for child in children:
                if child.wait():
                    raise RuntimeError(f'{command} failed with status {child.returncode}')
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
                child.wait()
        samples = [list(map(int, result.split())) for result in results]
        totals = [sum(column) for column in zip(*samples, strict=True)]
        seconds = child_cpu() - cpu if binary else totals[6] / 1e9
        rows = n * workers
        db = sqlite3.connect(path)
        try:
            count = db.execute('SELECT count(*) FROM contacts').fetchone()
            if count != (10000 + rows,) or db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                raise RuntimeError('incorrect database after writes')
        finally:
            db.close()
        stages = ' '.join(f'{v / rows / 1e6:8.3f}' for v in totals[:5])
        print(f'{mode:6} {workers} {rows / elapsed:9.1f} {seconds / elapsed * 100:6.1f} {stages} {totals[5]:6}', flush=True)


def drain(cursor):
    rows = total = 0
    for rows, row in enumerate(cursor, 1):
        total += rows * row[0]
    return rows, total


def time_query(db, name, sql, params, n):
    plan = db.execute('EXPLAIN QUERY PLAN ' + sql, params).fetchall()
    expected = drain(db.execute(sql, params))
    start = time.monotonic_ns()
    for _ in range(n):
        if drain(db.execute(sql, params)) != expected:
            raise RuntimeError(name)
    elapsed = time.monotonic_ns() - start
    print('sqlite', name, expected, f'{elapsed / n / 1e6:.3f} ms', plan)
    return expected


def scans(seed, n, binaries):
    db = sqlite3.connect(seed, cached_statements=16)
    expected = {}
    try:
        for name, (sql, params) in QUERIES.items():
            expected[name] = time_query(db, name, sql, params, n)
            if name in ('search', 'count'):
                full = sql.replace('FROM contacts', 'FROM contacts NOT INDEXED')
                if time_query(db, name + ' table', full, params, n) != expected[name]:
                    raise RuntimeError(f'{name} differs without index')
    finally:
        db.close()
    for version, binary in binaries.items():
        output = subprocess.check_output([binary, 'scan', seed, str(n), *(q[0] for q in QUERIES.values())], text=True)
        names = iter(QUERIES)
        for line in output.splitlines():
            if line.startswith('result '):
                name = next(names)
                rows, total, elapsed = map(int, line.split()[1:])
                if (rows, total) != expected[name]:
                    raise RuntimeError((version, name, rows, total))
                print(version, name, f'{elapsed / n / 1e6:.3f} ms')
            else:
                print(line)
        if list(names):
            raise RuntimeError('missing scan results')


def benchmark(folder, binaries, inserts, runs):
    print(platform.platform(), sys.version.split()[0], 'SQLite', sqlite3.sqlite_version)
    print(inserts, 'inserts per process,', runs, 'warm executions per query')
    print('WAL FULL, autocheckpoint 1000, fullfsync OFF, SQLite checkpoint_fullfsync ON')
    crud.seed(folder / 'seed', 10000)
    seed = folder / 'seed' / crud.DB
    scans(seed, runs, binaries)
    for version, binary in {'sqlite': None, **binaries}.items():
        print(version, 'ms per insert, CPU 100% = one core, retries on open only')
        print('mode   p  writes/s   CPU%     open    begin  execute   commit    close  retry')
        for mode in ('reopen', 'keep'):
            for workers in (1, 2, 4, 8):
                writes(seed, binary, mode, workers, inserts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inserts', type=int, default=100)
    parser.add_argument('--runs', type=int, default=100)
    args = parser.parse_args()
    if min(args.inserts, args.runs) < 1:
        parser.error('counts must be positive')
    with tempfile.TemporaryDirectory(prefix='agent-bsqlite-') as tmp:
        folder = Path(tmp)
        pinned = subprocess.check_output([ROOT / 'bin/blood', '--version'], text=True).split()[1]
        binaries = {v: build(folder / v, v) for v in (pinned, '0.0.28')}
        benchmark(folder, binaries, args.inserts, args.runs)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--worker']:
        sqlite_worker(sys.argv[2], sys.argv[3], int(sys.argv[4]))
    else:
        main()
