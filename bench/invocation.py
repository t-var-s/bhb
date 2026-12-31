"""Measure fresh processes and repeated evaluations of prepared BHB files."""
import os
from pathlib import Path
import platform
import re
import statistics
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
BHB = HERE.parent / 'build/bhb'


def report(label, samples):
    print(f'{label} (n={len(samples)}) mean {statistics.mean(samples):.4f} ms, '
          f'sd {statistics.stdev(samples):.4f}, range {min(samples):.4f}–{max(samples):.4f}')


def cold(command):
    times = []
    for _ in range(55):
        start = time.perf_counter_ns()
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL)
        times.append((time.perf_counter_ns() - start) / 1e6)
    return times[5:]


def peak_memory(command):
    mac = sys.platform == 'darwin'
    result = subprocess.run(['/usr/bin/time', '-l' if mac else '-v', *command],
                            check=True, capture_output=True, text=True, env=dict(os.environ, LC_ALL='C'))
    pattern = r'(\d+)\s+maximum resident set size' if mac else r'Maximum resident set size \(kbytes\):\s*(\d+)'
    match = re.search(pattern, result.stderr)
    if not match:
        raise RuntimeError(result.stderr)
    return int(match[1]) / (1024 ** 2 if mac else 1024)


def warm(file, size, iterations):
    command = [BHB, 'bench', file, '--iterations']
    samples = []
    for _ in range(5):
        result = subprocess.check_output([*command, str(iterations)], text=True).strip()
        match = re.fullmatch(rf'([0-9.]+) ms per render, {size} bytes, {iterations} iterations', result)
        if not match:
            raise RuntimeError(f'unexpected benchmark output: {result}')
        samples.append(float(match[1]))
    report(f'{file.name} warm, {iterations} calls per round', samples)
    if Path('/usr/bin/time').exists():
        for count in (iterations, 10 * iterations):
            peak = peak_memory([*command, str(count)])
            print(f'  peak RSS over {count} calls: {peak:.2f} MiB')
    else:
        print('  peak RSS unavailable without /usr/bin/time')


def main():
    print(platform.platform(), platform.machine(), f'BHB executable {BHB.stat().st_size} bytes')
    print(subprocess.check_output(['php', '-v'], text=True).splitlines()[0])
    hello = [BHB, 'run', HERE / 'hello.bhb']
    php = ['php', HERE / 'hello.php']
    periods = HERE / 'periods.bhb'
    table = HERE / 'table.bhb'
    rule = b'{"current":[14,21],"previous":[7,14]}'
    expected = subprocess.check_output(['php', HERE / 'table.php'])
    for command, output in [(hello, b'Hello, world!\n'), (php, b'Hello, world!\n'),
                            ([BHB, 'run', periods], rule), ([BHB, 'run', table], expected)]:
        if subprocess.check_output(command) != output:
            raise RuntimeError(f'wrong output from {command}')
    report('BHB hello cold', cold(hello))
    report('PHP hello cold', cold(php))
    warm(periods, len(rule), 100000)
    warm(table, len(expected), 300)


if __name__ == '__main__':
    main()
