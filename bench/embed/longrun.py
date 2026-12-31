"""Alternate successful and failing calls in one embedding host, then time edits and reloads."""
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
HOST = HERE.parents[1] / 'build/bhb-host'

RULE = """<?php
function card($article) {
    if ($article['title'] === '') { throw new ValueError('missing title'); }
    $words = [];
    foreach (explode(' ', $article['body']) as $word) { $words[] = str_upper($word); }
    ?><h2><?= $article['title'] ?></h2><?php
    return ['words' => $words, 'count' => count($words), 'version' => VERSION];
}
"""

GOOD = [{'title': 'A & B', 'body': 'one two three four five six seven eight'}]
BAD = [{'title': '', 'body': 'x'}]


def rss_kib(pid):
    return int(subprocess.run(['ps', '-o', 'rss=', '-p', str(pid)], check=True,
                              capture_output=True, text=True).stdout)


def call(proc, args):
    proc.stdin.write(json.dumps(args) + '\n')
    proc.stdin.flush()
    return json.loads(proc.stdout.readline())


def write_rule(path, version):
    path.write_text(RULE.replace('VERSION', str(version)))


def main():
    calls = int(sys.argv[1]) if len(sys.argv) > 1 else 200_000
    with tempfile.TemporaryDirectory(prefix='bhb-longrun-') as directory:
        rule = Path(directory) / 'card.bhb'
        write_rule(rule, 1)
        proc = subprocess.Popen([HOST, 'lines', rule, 'card'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                text=True, bufsize=1)
        try:
            first = call(proc, GOOD)
            assert first['value']['count'] == 8 and first['output'] == '<h2>A &amp; B</h2>', first
            samples = []
            step = max(1, calls // 10)
            start = time.perf_counter()
            for i in range(1, calls + 1):
                reply = call(proc, GOOD if i % 2 else BAD)
                if i % 2 == 0:
                    assert reply['error']['category'] == 'uncaught-exception', reply
                if i % step == 0:
                    samples.append(rss_kib(proc.pid))
            elapsed = time.perf_counter() - start
            assert call(proc, GOOD) == first, 'replay differs from the first call'
            print(f'{calls} alternating calls in {elapsed:.2f} s, {elapsed / calls * 1e6:.1f} µs per round trip')
            print('RSS KiB every', step, 'calls:', ' '.join(str(s) for s in samples))

            delays = []
            for version in range(2, 52):
                time.sleep(0.01)
                write_rule(rule, version)
                started = time.perf_counter()
                reply = call(proc, GOOD)
                delays.append((time.perf_counter() - started) * 1000)
                assert reply['value']['version'] == version, reply
            unchanged = []
            for _ in range(50):
                started = time.perf_counter()
                call(proc, GOOD)
                unchanged.append((time.perf_counter() - started) * 1000)
            print(f'first call after an edit: median {statistics.median(delays):.3f} ms, '
                  f'max {max(delays):.3f} ms; unchanged: median {statistics.median(unchanged):.3f} ms')

            rule.write_text('<?php function card($article) { return [ }')
            broken = call(proc, GOOD)
            assert broken['error']['category'] == 'syntax-error', broken
            write_rule(rule, 99)
            assert call(proc, GOOD)['value']['version'] == 99
            print('an invalid edit returned syntax-error and the next valid edit loaded')
        finally:
            proc.kill()
            proc.wait()


if __name__ == '__main__':
    main()
