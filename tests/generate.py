# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///

"""Compare seeded, warning-free programs with PHP and both BHB collection modes."""

import argparse
import json
import random
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BHB = HERE.parent / "build/bhb"
PHP = ["php", "-d", f"auto_prepend_file={HERE / 'polyfill.php'}",
       "-d", "error_reporting=-1", "-d", "display_errors=stderr", "-d", "log_errors=1"]


def expression(rng, leaf, depth):
    if not depth:
        return leaf
    inner = expression(rng, leaf, depth - 1)
    other = rng.choice(["$v", "'<' . $k", "str_upper($v)", "piece($v, 1)", "str_slice($s, 0, 3)"])
    return rng.choice([
        f"piece({inner}, {rng.randrange(3)})",
        f"({other} . ':' . {inner})",
        f"({inner} . {other})",
        f"pair_text([{other}], {inner})",
        f"pair_text([{inner}], piece({other}))",
        f"array_join([{other}, {inner}, $v], '/')",
        f"(['a' => {other}, 'b' => {inner}]['b'])",
        f"match ('x' . $k) {{ piece('?', 1) => 'bad', 'x' . $k => {inner}, default => 'no' }}",
        f"($k === 0 ? {inner} : piece({other}))",
        f"($missing[$k] ?? {inner})",
    ])


def value_checks(rng):
    values = [rng.randint(-1000, 1000) for _ in range(rng.randint(2, 8))]
    x, y = values[:2]
    integer = rng.randint(-9_000_000_000, 9_000_000_000)
    decimal = rng.randint(-100000, 100000) / 1000
    places = rng.randint(-2, 3)
    return f"""$numbers = json_parse('{json.dumps(values)}');
$a = ['x' => {x}, 'y' => {y}]; $b = ['y' => {x}, 'x' => {y}];
echo json_encode([array_sorted($numbers), $a > $b, $a >= $b, $a <=> $b,
    round({integer}, 6), round({decimal}, {places}), number_format({decimal}, {places})]);"""


def program(rng):
    items = ", ".join(repr(rng.choice("abcXYZ") + str(rng.randrange(10)))
                      for _ in range(rng.randint(1, 4)))
    recurse = expression(rng, "walk_text($n - 1, $rows)", rng.randint(1, 4))
    loop = expression(rng, "piece($v)", rng.randint(1, 4))
    outer = expression(rng, f"walk_text({rng.randint(1, 4)}, $rows)", rng.randint(1, 4))
    append = rng.choice(["$s .=", "$s = $s .", "$s = $s . '-' ."])
    change = rng.choice(["$rows[] = $v;", "$rows[$k] = piece($v);", "$copy = $rows; $copy[] = $v;"])
    trigger = rng.choice([
        "throw new RuntimeException($v, 7);",
        "$s .= $absent ?? throw new ValueError($v);",
        "$s .= match ($k) { 0 => throw new Exception($v), default => 'ok' };",
        "$s .= 1 / $k;",
        "$s .= piece($v);",
    ])
    on_error = rng.choice([
        "throw $e;",
        "throw new RuntimeException('wrapped', $n, $e);",
        "return $s . $e->getMessage();",
        "$s .= $e->getCode(); continue;",
        "break;",
    ])
    after = rng.choice(["break;", "continue;", "return $s;", "$s .= 'x';"])
    cleanup = rng.choice([
        "echo piece('f', 1);",
        "foreach ([1, 2] as $i) { $s .= $i; }",
        "if ($n === 1) throw new Error('cleanup');",
        "try { throw new Exception('inner'); } catch (Exception $inner) { echo $inner->getMessage(); }",
    ])
    return f"""<?php
{value_checks(rng)}
$rows = [{items}]; $s = 's'; $k = 0; $v = $rows[0];
try {{
    echo {outer};
}} catch (Throwable $e) {{
    while ($e !== null) {{
        echo $e->getMessage(), $e->getCode();
        $e = $e->getPrevious();
    }}
}} finally {{
    echo '|', json_encode($rows);
}}

function walk_text($n, $rows) {{
    $s = ''; $s .= 'n' . $n;
    try {{
        foreach ($rows as $k => $v) {{
            {change}
            try {{
                if ($n > 0 && $k === 0) {{
                    {append} {recurse};
                    continue;
                }}
                if ($k === 0) {{ {trigger} }}
                {append} {loop};
                if ($k === 1) {{ {after} }}
            }} catch (Exception | ArithmeticError $e) {{
                {on_error}
            }} finally {{
                {cleanup}
            }}
        }}
        return $s;
    }} finally {{
        echo $n;
        $s = 'changed';
    }}
}}

function piece($v, $n = 1 + {rng.randrange(2)}) {{
    $s = $v;
    for ($i = 0; $i < $n; $i++) {{
        $junk = [$v . $i];
        $s .= '{rng.choice("!_+")}';
    }}
    return $s;
}}

function pair_text($a, $b) {{
    $a[] = $b;
    return array_join($a, ':');
}}
"""


def output(command):
    result = subprocess.run(command, capture_output=True, timeout=10)
    if result.returncode or result.stderr:
        raise ValueError(f"{command} exited {result.returncode}, stderr={result.stderr!r}")
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--count", type=int, default=100)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be positive")
    rng = random.Random(args.seed)
    with tempfile.TemporaryDirectory(prefix="bhb-generate-") as directory:
        path = Path(directory) / "case.bhb"
        for i in range(args.count):
            source = program(rng)
            path.write_text(source)
            try:
                expected = output([*PHP, path])
                for options in ([], ["--collect-every-loop"]):
                    actual = output([BHB, "run", path, *options])
                    if actual != expected:
                        raise ValueError(f"BHB {options} gave {actual!r}, PHP gave {expected!r}")
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                failure = Path(tempfile.mkdtemp(prefix="bhb-failure-")) / f"{args.seed}-{i}.bhb"
                failure.write_text(source)
                print(source)
                raise SystemExit(f"seed {args.seed}, case {i}, saved {failure}\n{error}") from error
    print(f"seed {args.seed}, {args.count} programs matched PHP in both collection modes")


if __name__ == "__main__":
    main()
