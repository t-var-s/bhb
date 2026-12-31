# /// script
# requires-python = ">=3.11"
# dependencies = ["PyYAML==6.0.5"]
# ///

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import yaml

from server import concurrent_writers, run_server_case, server_case

HERE = Path(__file__).resolve().parent
CASES = HERE.parent / "references/tests.yaml"
SYMLINK = "data/link is a symbolic link to a file outside the application directory"
NESTED = ("the source is <?= followed by 200,000 opening parentheses, 1, "
          "200,000 closing parentheses and ?>")
RUN_BODY = "run.prints_body_only"
RUN_ERROR = "run.error_goes_to_standard_error"
STDERR_RULE = "standard error names undefined-variable, index.bhb and line 1, and the exit status is not zero"
FILE_RULE = re.compile(r"(data/\S+) (exists|does not exist)")
UNIX_TIME = "the Unix time of the request, within 60 seconds"
UTC_TIME = "UTC wall-clock time of the request, within 60 seconds"

CASE_KEYS = "id status oracle oracle_php note source files request requests setup expect embed"
EMBED_KEYS = "function args grants data steps calls describe"
CALL_KEYS = "args edit expect"
EMBED_EXPECT = "value output exited error at uses files_after"
REQUEST_KEYS = "method path headers body"
SUPPORTED = """output error status headers files_after after outside_file_unchanged
    output_matches output_includes output_excludes"""
UNSUPPORTED = """output_first output_second second_output
    listening_addresses every_input_ends_in log_includes"""
EXPECT_KEYS = SUPPORTED + " " + UNSUPPORTED


class SuiteLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        fields = super().construct_mapping(node, deep)
        if len(fields) != len(node.value):
            raise ValueError(f"duplicate YAML key in mapping at line {node.start_mark.line + 1}")
        return fields


def check_keys(case_id, fields, allowed):
    unknown = fields.keys() - allowed.split()
    if unknown:
        raise ValueError(f"{case_id}: unknown key(s) {unknown}")


def check_paths(name, files):
    for path in files:
        if Path(path).is_absolute() or ".." in Path(path).parts:
            raise ValueError(f"{name}: invalid application path {path!r}")


def check_expect(name, expect):
    check_keys(name, expect, EXPECT_KEYS)
    if not expect:
        raise ValueError(f"{name}: empty expect")
    if name == RUN_ERROR and expect.setdefault("error", "undefined-variable") != "undefined-variable":
        raise ValueError(f"{name}: expected an undefined-variable error")
    if "error" in expect and (not expect["error"] or expect.get("output", "") != ""):
        raise ValueError(f"{name}: errors require a category and empty stdout")
    if isinstance(expect.get("files_after"), dict):
        check_paths(name, expect["files_after"])
    for key in ("output_includes", "output_excludes"):
        if key in expect and not isinstance(expect[key], list):
            raise ValueError(f"{name}: {key} must be a list")


def check_embed(name, case):
    embed = case["embed"]
    check_keys(name, embed, EMBED_KEYS)
    check_paths(name, case.get("files", {}))
    if "source" not in case:
        raise ValueError(f"{name}: embed cases need a source")
    steps = embed.get("calls", [{"args": embed.get("args", []), "expect": case.get("expect")}])
    if "calls" in embed and ("expect" in case or "args" in embed):
        raise ValueError(f"{name}: calls replace args and expect")
    for step in steps:
        check_keys(name, step, CALL_KEYS)
        if "edit" in step:
            check_paths(name, step["edit"])
            continue
        if not step.get("expect"):
            raise ValueError(f"{name}: empty expect")
        check_keys(name, step["expect"], EMBED_EXPECT)
    embed["sequence"] = steps


def load_cases():
    cases = {}
    suite = yaml.load(CASES.read_text(encoding="utf-8"), Loader=SuiteLoader)
    for case in suite["tests"]:
        name = case["id"]
        if name in cases:
            raise ValueError(f"duplicate id {name}")
        check_keys(name, case, CASE_KEYS)
        if case["status"] not in ("open", "decided", "deferred"):
            raise ValueError(f"{name}: unknown status {case['status']!r}")
        if "oracle" in case and case["oracle"] != "php":
            raise ValueError(f"{name}: unknown oracle {case['oracle']!r}")
        if "oracle_php" in case and (case.get("oracle") != "php" or not re.fullmatch(r"\d+\.\d+", str(case["oracle_php"]))):
            raise ValueError(f"{name}: oracle_php needs oracle: php and a version like \"8.6\"")
        if "embed" in case:
            check_embed(name, case)
            cases[name] = case
            continue
        check_keys(name, case.get("request", {}), REQUEST_KEYS)
        for request in case.get("requests", []):
            check_keys(name, request, REQUEST_KEYS + " expect")
            check_expect(name, request["expect"])
        if "requests" not in case or "expect" in case:
            check_expect(name, case["expect"])
        files = case.get("files", {})
        if "source" in case and "index.bhb" in files:
            raise ValueError(f"{name}: source and files both define index.bhb")
        check_paths(name, files)
        if case.get("setup") == NESTED:
            case["source"] = "<?= " + "(" * 200_000 + "1" + ")" * 200_000 + " ?>"
        cases[name] = case
    return cases


def needs_http(case):
    expect = case.get("expect", {})
    implied = "error" in expect and expect.get("status") == 500
    return "request" in case or "headers" in expect or ("status" in expect and not implied)


def skip_reason(case, target):
    name = case["id"]
    expect = case.get("expect", {})
    if "embed" in case:
        return "embedding has no PHP counterpart" if target == "php" else None
    if target == "bhb":
        if case["status"] == "deferred":
            return "deferred"
        if server_case(case):
            return None
    elif needs_http(case) and not shutil.which("php-cgi"):
        return "php-cgi missing"

    unsupported = "expectation not supported by the runner: "
    if "requests" in case:
        return unsupported + "requests"
    for key in expect:
        if key in UNSUPPORTED.split():
            return unsupported + key
    run_setup = name in (RUN_BODY, RUN_ERROR) and case.get("setup") == "bhb run index.bhb"
    if "setup" in case and case["setup"] not in (SYMLINK, NESTED) and not run_setup:
        return unsupported + "setup"
    if "source" not in case:
        return unsupported + "source"
    stderr_rule = name == RUN_ERROR and expect.get("after") == STDERR_RULE
    if "after" in expect and not FILE_RULE.fullmatch(expect["after"]) and not stderr_rule:
        return unsupported + "after"
    if "output_matches" in expect and expect["output_matches"] not in (UNIX_TIME, UTC_TIME):
        return unsupported + "output_matches"
    if not isinstance(expect.get("files_after", {}), dict):
        return unsupported + "files_after"
    if "outside_file_unchanged" in expect and (case.get("setup") != SYMLINK or expect["outside_file_unchanged"] is not True):
        return unsupported + "outside_file_unchanged"
    if target == "php" and "error" in expect:
        return unsupported + "error"


def implemented_ids(cases):
    lines = (HERE / "implemented.txt").read_text(encoding="utf-8").splitlines()
    ids = {line.partition("#")[0].strip() for line in lines} - {""}
    for name in sorted(ids):
        if name not in cases:
            raise ValueError(f"implemented.txt: unknown id {name}")
        if reason := skip_reason(cases[name], "bhb"):
            raise ValueError(f"implemented.txt: {name}: {reason}")
    return ids


def php_version(binary):
    result = subprocess.run([binary, "-v"], check=False, capture_output=True, timeout=10)
    match = re.match(rb"PHP ((\d+)\.(\d+)\S*)", result.stdout)
    if result.returncode or not match or (int(match[2]), int(match[3])) < (8, 3):
        raise ValueError(f"{binary} 8.3 or later required, got {result.stdout!r} {result.stderr!r}")
    return match[1].decode()


def major_minor(version):
    return tuple(int(part) for part in re.findall(r"\d+", version)[:2])


def older_oracle(case, php):
    needed = str(case.get("oracle_php", ""))
    if needed and major_minor(php) < major_minor(needed):
        return f"needs PHP {needed} or later, found {php}"


def php_request(request, app):
    uri = request.get("path", "/index.bhb")
    body = request.get("body", "").encode()
    env = dict(DOCUMENT_ROOT=str(app), PATH_INFO=uri.partition("?")[0],
               SCRIPT_NAME=uri.partition("?")[0], REQUEST_URI=uri,
               REQUEST_METHOD=request.get("method", "GET"), QUERY_STRING=uri.partition("?")[2],
               HTTP_HOST="localhost", REMOTE_ADDR="127.0.0.1", CONTENT_LENGTH=str(len(body)))
    launcher = app.parent / "cgi.php"
    launcher.write_bytes(b"<?php chdir(__DIR__ . '/app/data'); require __DIR__ . '/app/index.bhb';")
    env = dict(os.environ, **env, REDIRECT_STATUS="200", SCRIPT_FILENAME=str(launcher))
    for key, value in request.get("headers", {}).items():
        key = key.upper().replace("-", "_")
        env[key if key in ("CONTENT_TYPE", "CONTENT_LENGTH") else "HTTP_" + key] = value
    return env, body


def pdo_case(case):
    return "embed" not in case and (case["id"].startswith(("sqlite.", "errors.pdo_"))
            or re.search(r"\bnew\s+PDO\s*\(", case.get("source", ""), re.I) is not None)


def run_local(case, app, args, started):
    entry = app / "index.bhb"
    if "request" in case:
        query = urlsplit(case["request"]["path"]).query
        (app / "data/query.json").write_text(json.dumps(dict(parse_qsl(query, keep_blank_values=True))))
        entry.write_text("<?php $_GET = json_parse(file_get_contents('query.json')); ?>" + case["source"])
        case = case.copy()
        del case["request"]

    def run_once():
        result = subprocess.run([args.bhb, "run", entry], cwd=app, input=b"",
                                check=False, capture_output=True, timeout=args.timeout)
        return compare(case, app, result, started)

    if case["id"] == "sqlite.concurrent_writers_both_succeed":
        return concurrent_writers(app, args.timeout, run_once)
    return run_once()


def invoke(case, app, args, started):
    entry = app / "index.bhb"
    data = app / "data"
    data.mkdir(parents=True)
    for name, content in case.get("files", {}).items():
        path = app / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode())
    if "source" in case:
        entry.write_bytes(case["source"].encode())
    if case.get("setup") == SYMLINK:
        outside = app.parent / "outside"
        outside.write_bytes(b"original")
        (data / "link").symlink_to(outside)

    if "embed" in case:
        return run_embed(case, app, args)
    if args.target == "bhb":
        if args.pdo_http or (not pdo_case(case) and server_case(case)):
            problem = run_server_case(case, app, args, matches_time)
            if not problem and (rule := FILE_RULE.fullmatch(case.get("expect", {}).get("after", ""))):
                if os.path.lexists(app / rule[1]) != (rule[2] == "exists"):
                    return f"expected {rule[0]}"
            return problem
        return run_local(case, app, args, started)

    deadline = time.monotonic() + args.timeout
    templates = [p for p in app.rglob("*.bhb") if p.is_file() and re.search(rb"<\?(=|bhb)", p.read_bytes(), re.I)]
    if templates:
        rewrite = subprocess.run(["php", HERE / "escape_echo.php", *templates],
                                 check=False, capture_output=True, timeout=args.timeout)
        if rewrite.returncode or rewrite.stderr or rewrite.stdout:
            raise ValueError(f"{case['id']}: PHP rewrite failed: {rewrite!r}")
    options = ["-d", f"auto_prepend_file={HERE / 'polyfill.php'}", "-d", "date.timezone=UTC",
               "-d", "error_reporting=-1", "-d", "display_errors=1", "-d", "log_errors=1"]
    if needs_http(case):
        env, body = php_request(case.get("request", {}), app)
        command = ["php-cgi", *options]
    else:
        env, body = None, b""
        command = ["php", *options, entry]
    result = subprocess.run(command, cwd=data, env=env, input=body, check=False, capture_output=True,
                            timeout=deadline - time.monotonic())
    return compare(case, app, result, started)


def host_options(embed):
    options = []
    for grant in embed.get("grants", []):
        options += ["--grant", str(grant)]
    if "data" in embed:
        options += ["--data", embed["data"]]
    if "steps" in embed:
        options += ["--steps", str(embed["steps"])]
    return options


def describe_uses(description):
    found = {}
    for scope, uses in [(f["name"], f["uses"]) for f in description["functions"]] + [("(top level)", description["top_level"])]:
        lines = []
        for use in uses:
            text = f"{use['effect']} {use['operation']} {use['file']}:{use['line']}"
            if use["function"] and use["function"] != scope:
                text += f" in {use['function']}"
            if use["conditional"]:
                text += " (conditional)"
            if use["granted"]:
                text += " (granted)"
            lines.append(text)
        found[scope] = lines
    return found


def embed_reply(expect, reply):
    actual = {}
    if "error" in reply:
        error = reply["error"]
        actual["error"] = error["category"]
        if "at" in expect:
            actual["at"] = f"{error['file']}:{error['line']}"
    else:
        for key in ("value", "output", "exited"):
            if key in expect:
                actual[key] = reply[key]
    wanted = {key: value for key, value in expect.items() if key not in ("uses", "files_after")}
    if actual != wanted:
        return f"expected {wanted!r}\n  actual   {reply!r}"


def run_embed(case, app, args):
    embed = case["embed"]
    entry = app / "index.bhb"
    options = host_options(embed)
    if embed.get("describe"):
        result = subprocess.run([args.host, "describe", entry, *options], cwd=app, check=False,
                                capture_output=True, timeout=args.timeout)
        if result.returncode:
            return f"describe failed: {result.stderr!r}"
        found = describe_uses(json.loads(result.stdout))
        wanted = case["expect"]["uses"]
        actual = {scope: found.get(scope) for scope in wanted}
        return None if actual == wanted else f"expected {wanted!r}\n  actual   {found!r}"
    proc = subprocess.Popen([args.host, "lines", entry, embed["function"], *options], cwd=app,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    deadline = time.monotonic() + args.timeout
    try:
        for step in embed["sequence"]:
            for name, content in step.get("edit", {}).items():
                (app / name).write_bytes(content.encode())
            if "edit" in step:
                continue
            try:
                proc.stdin.write(json.dumps(step.get("args", [])).encode() + b"\n")
                proc.stdin.flush()
            except BrokenPipeError:
                pass
            line = proc.stdout.readline()
            if not line:
                proc.wait(timeout=max(0.1, deadline - time.monotonic()))
                stderr = proc.stderr.read().decode(errors="replace").strip()
                match = re.fullmatch(r"(.*?):(\d+): ([a-z-]+): .*", stderr)
                if not match:
                    return f"host stopped with status {proc.returncode}: {stderr!r}"
                line = json.dumps({"error": {"file": match[1], "line": int(match[2]), "category": match[3]}}).encode()
            if problem := embed_reply(step["expect"], json.loads(line)):
                return problem
            for name, content in step["expect"].get("files_after", {}).items():
                found = read_file(app / name)
                if found != (None if content is None else content.encode()):
                    return f"expected {name} to hold {content!r}\n  actual   {found!r}"
            if time.monotonic() > deadline:
                raise subprocess.TimeoutExpired(args.host, args.timeout)
    finally:
        proc.kill()
        proc.wait()
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            stream.close()


def read_file(path):
    return path.read_bytes() if path.is_file() else None


def cgi_response(stdout):
    head, separator, body = stdout.partition(b"\r\n\r\n")
    if not separator:
        return None, {}, stdout
    headers = {}
    for line in head.split(b"\r\n"):
        key, _, value = line.partition(b":")
        headers[key.lower()] = value.strip()
    status = headers.get(b"status", b"200").partition(b" ")[0]
    return int(status) if status.isdigit() else None, headers, body


def matches_time(rule, body, started):
    seconds = range(started - 60, int(time.time()) + 61)
    if rule == UNIX_TIME:
        return any(body == str(t).encode() for t in seconds)
    return any(body == time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(t)).encode() for t in seconds)


def compare(case, app, result, started):
    expect = case["expect"]
    body = result.stdout
    error = expect.get("error")
    expected = {"exit": 1 if error else 0}
    actual = {"exit": result.returncode, "stderr": result.stderr}
    if error:
        expected.update(output=b"", error=error)
        first = result.stderr.partition(b"\n")[0]
        match = re.fullmatch(rb"([^:\r\n]+):([1-9]\d*): ([a-z-]+): (.+)", first)
        if match and not match[1].startswith(b"/") and b".." not in match[1].split(b"/"):
            actual["error"] = match[3].decode()
            actual["location"] = match[1] + b":" + match[2]
        if case["id"] == RUN_ERROR:
            expected["location"] = b"index.bhb:1"
    else:
        expected["stderr"] = b""
    if needs_http(case):
        actual["status"], headers, body = cgi_response(body)
        expected["status"] = expect.get("status", 200)
        for key, value in expect.get("headers", {}).items():
            expected[f"header {key}"] = value.encode()
            actual[f"header {key}"] = headers.get(key.lower().encode())

    actual["output"] = body
    if "output" in expect:
        expected["output"] = expect["output"].encode()
    for key, wanted in (("output_includes", True), ("output_excludes", False)):
        for text in expect.get(key, []):
            expected[f"{key} {text}"] = wanted
            actual[f"{key} {text}"] = text.encode() in body
    if rule := expect.get("output_matches"):
        expected["output_matches"] = rule
        actual["output_matches"] = rule if matches_time(rule, body, started) else None
    for name, content in expect.get("files_after", {}).items():
        expected[f"file {name}"] = None if content is None else content.encode()
        actual[f"file {name}"] = read_file(app / name)
    if rule := FILE_RULE.fullmatch(expect.get("after", "")):
        expected[rule[0]] = True
        actual[rule[0]] = os.path.lexists(app / rule[1]) == (rule[2] == "exists")
    if "outside_file_unchanged" in expect:
        expected["outside"] = b"original"
        actual["outside"] = read_file(app.parent / "outside")
    if any(actual.get(key) != value for key, value in expected.items()):
        return f"expected {expected!r}\n  actual   {actual!r}"


def run_case(case, args):
    with tempfile.TemporaryDirectory(prefix="bhb-") as directory:
        app = Path(directory).resolve() / "app"
        started = int(time.time())
        try:
            return invoke(case, app, args, started)
        except subprocess.TimeoutExpired as exc:
            return (f"expected {case['expect']!r}\n  actual   timeout after {args.timeout:g}s, "
                    f"exit unavailable, output {exc.stdout or b''!r}, stderr {exc.stderr or b''!r}")


def run(args):
    cases = load_cases()
    implemented = implemented_ids(cases)
    filters = args.ids + args.k
    if args.target == "php":
        cases = {name: case for name, case in cases.items() if case.get("oracle") == "php"}
    elif not filters and not args.all:
        if not implemented:
            print("No BHB case is implemented yet.")
            return 0
        cases = {name: case for name, case in cases.items() if name in implemented}
    if args.pdo_http:
        cases = {name: case for name, case in cases.items() if pdo_case(case)}
    if filters:
        cases = {name: case for name, case in cases.items() if any(s in name for s in filters)}
    if not cases:
        raise ValueError("no matching cases")

    if args.target == "php":
        args.php = php_version("php")
        print(f"PHP {args.php}")
        if any(needs_http(case) for case in cases.values()) and shutil.which("php-cgi"):
            print(f"php-cgi {php_version('php-cgi')}")
    else:
        args.bhb = args.bhb.resolve()
        args.host = args.host.resolve()
        if any("embed" in case for case in cases.values()) and not shutil.which(str(args.host)):
            raise ValueError(f"missing or non-executable embedding host: {args.host}")
        if not shutil.which(str(args.bhb)) and any(not skip_reason(case, "bhb") for case in cases.values()):
            raise ValueError(f"missing or non-executable BHB binary: {args.bhb}")

    counts = {"pass": 0, "fail": 0, "not implemented": 0, "skipped": 0}
    for name, case in cases.items():
        unlisted = args.target == "bhb" and args.all and name not in implemented
        if reason := skip_reason(case, args.target) or (args.target == "php" and older_oracle(case, args.php)):
            outcome = "skipped"
            print(f"{outcome} {name} ({reason})")
        elif problem := run_case(case, args):
            outcome = "not implemented" if unlisted and not filters else "fail"
            print(f"{outcome} {name}")
            if outcome == "fail":
                print(f"  {problem}")
        else:
            outcome = "pass"
            print(f"pass {name}" + (" (add to implemented.txt)" if unlisted else ""))
        counts[outcome] += 1
    print(", ".join(f"{n} {label}" for label, n in counts.items()))
    return int(bool(counts["fail"]))


def main():
    parser = argparse.ArgumentParser(description="Run BHB cases or check the PHP oracle.")
    parser.add_argument("--target", choices=("bhb", "php"), default="bhb")
    parser.add_argument("--bhb", type=Path, default=HERE.parent / "build/bhb")
    parser.add_argument("--host", type=Path, default=HERE.parent / "build/bhb-host",
                        help="the example embedding host, for embed cases")
    parser.add_argument("--pdo-http", action="store_true", help="run only PDO cases, through bhb serve")
    parser.add_argument("--all", action="store_true", help="also try unimplemented BHB cases")
    parser.add_argument("--timeout", type=float, default=10, help="seconds per case (default 10)")
    parser.add_argument("-k", action="append", default=[], metavar="TEXT", help="match id substring")
    parser.add_argument("ids", nargs="*", help="match any id substring")
    args = parser.parse_intermixed_args()
    if args.pdo_http and args.target != "bhb":
        parser.error("--pdo-http requires the BHB target")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be positive and finite")
    try:
        return run(args)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError, subprocess.TimeoutExpired) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
