# /// script
# requires-python = ">=3.11"
# dependencies = ["PyYAML==6.0.5"]
# ///

"""Damage the tests.yaml programs at random and check that BHB always ends in output or a BHB error."""

import argparse
import random
import re
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
BHB = HERE.parent / "build/bhb"
DIAGNOSTIC = re.compile(rb"[^:]+:\d+: [a-z-]+: ")
FRAGMENTS = [
    "try{", "}catch(Throwable $e){", "}finally{", "throw ", "new Exception('x')", "function f(){", "return ", "f()",
    "foreach($a as $b)", "match(1){", "=>", "[", "]", "(", ")", "{", "}", "$a", "=", ".=", ";", "?", "??", "?>", "<?=",
    '"', '"{$a[', "...", "&", "::", "continue 2;", "break;", "exit;", "print ", "->getPrevious()", "unset($a[1]);",
    "file_put_contents('m', $a)", "int_parse(", "date(", "json_encode($e)", "min($a)", "var_dump($e)",
]


def mutate(rng, sources):
    text = rng.choice(sources)
    for _ in range(rng.randint(1, 5)):
        at = rng.randrange(len(text) + 1)
        other = rng.choice(sources)
        start = rng.randrange(len(other) + 1)
        text = rng.choice([
            lambda: text[:at] + text[at + rng.randint(1, 12):],
            lambda: text[:at] + rng.choice(FRAGMENTS) + text[at:],
            lambda: text[:at] + other[start:start + rng.randint(1, 60)] + text[at:],
        ])()
    return text


def check(seed, index, sources):
    source = mutate(random.Random(f"{seed}-{index}"), sources)
    with tempfile.TemporaryDirectory(prefix="bhb-mutate-") as directory:
        path = Path(directory) / "case.bhb"
        path.write_text(source)
        (path.parent / "data").mkdir()
        try:
            result = subprocess.run([BHB, "run", path], capture_output=True, timeout=30)
        except subprocess.TimeoutExpired:
            return source, "timed out"
    if result.returncode == 0 or result.returncode == 1 and DIAGNOSTIC.match(result.stderr):
        return None
    return source, f"exited {result.returncode}: {result.stderr[-300:]!r}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--seconds", type=float, default=30)
    args = parser.parse_args()
    cases = yaml.safe_load((HERE.parent / "references/tests.yaml").read_text())["tests"]
    sources = [case["source"] for case in cases if case.get("source")]
    end = time.monotonic() + args.seconds
    count = 0
    with ThreadPoolExecutor(6) as pool:
        while time.monotonic() < end:
            batch = range(count, count + 200)
            for failure in pool.map(lambda index: check(args.seed, index, sources), batch):
                if failure:
                    raise SystemExit(f"seed {args.seed}\n{failure[0]}\n{failure[1]}")
            count += len(batch)
    print(f"seed {args.seed}, {count} damaged programs ended in output or a BHB error")


if __name__ == "__main__":
    main()
