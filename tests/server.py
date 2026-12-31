import concurrent.futures
import contextlib
import http.client
import os
import re
import selectors
import signal
import sqlite3
import subprocess
import threading
import time


def server_case(case):
    if case["id"].startswith("cgi."):
        return False
    return (case["id"].startswith(("http.", "isolation.", "serve."))
            or case["id"] in ("limits.parser_never_crashes_the_process", "sqlite.concurrent_writers_both_succeed")
            or "request" in case or "requests" in case or "status" in case.get("expect", {}))


@contextlib.contextmanager
def running_server(app, args):
    options = ["--database-processes"] if args.database_processes else []
    proc = subprocess.Popen([args.bhb, "serve", app, "--port", "0", *options], cwd=app.parent,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, start_new_session=True)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(proc.stderr, selectors.EVENT_READ)
            if not selector.select(args.timeout):
                raise ValueError("server failed to announce its port")
        ready = proc.stderr.readline()
        match = re.search(rb"http://127\.0\.0\.1:(\d+)", ready)
        if not match:
            raise ValueError(f"server failed to start: {ready!r}")
        yield proc, int(match[1])
    finally:
        if proc.poll() is None:
            proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
        proc.stderr.close()
        if proc.returncode:
            raise ValueError(f"server exited with {proc.returncode}")


def request(port, timeout, method="GET", path="/index.bhb", body="", headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        connection.request(method, path, body.encode() if body else None, headers or {})
        response = connection.getresponse()
        return response.status, response.read(), dict((k.lower(), v) for k, v in response.getheaders())
    finally:
        connection.close()


def check_response(response, expect):
    status, body, headers = response
    if status != expect.get("status", 200):
        return f"expected {expect!r}, received HTTP {status} {body[:300]!r}"
    if "output" in expect and body != expect["output"].encode():
        return f"expected {expect['output']!r}, received {body[:300]!r}"
    for key, value in expect.get("headers", {}).items():
        if headers.get(key.lower()) != value:
            return f"expected {key} {value!r}, received {headers!r}"
    for text in expect.get("output_includes", []) + ([expect["error"]] if "error" in expect else []):
        if text.encode() not in body:
            return f"missing {text!r} in {body[:300]!r}"
    for text in expect.get("output_excludes", []):
        if text.encode() in body:
            return f"unexpected {text!r} in {body[:300]!r}"


def concurrent_requests(app, request_page, proc, kill, timeout):
    (app / "slow.bhb").write_text("<?php $s='a';for($i=0;$i<16;$i++)$s.=$s;"
                                  "for($i=0;$i<3000;$i++)$x=str_upper($s);echo 'done';")
    (app / "ok.bhb").write_text("ok")
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        slow = pool.submit(request_page, path="/slow.bhb")
        deadline = time.monotonic() + timeout
        while not slow.done() and time.monotonic() < deadline:
            children = subprocess.run(["pgrep", "-P", str(proc.pid), "-f", "bhb-worker-v1"], capture_output=True,
                                      timeout=timeout).stdout.split()
            if children:
                break
        else:
            return "did not observe child process"
        pid = int(children[0])
        os.kill(pid, signal.SIGSTOP)
        try:
            fast = pool.submit(request_page, path="/ok.bhb")
            if kill:
                os.kill(pid, signal.SIGKILL)
            if problem := check_response(fast.result(), {"output": "ok"}):
                return problem
            if not kill and slow.done():
                return "slow request ended before the other request"
        finally:
            if not kill:
                os.kill(pid, signal.SIGCONT)
        expected = {"status": 500, "error": "worker-error"} if kill else {"output": "done"}
        return check_response(slow.result(), expected) or check_response(request_page(path="/ok.bhb"), {"output": "ok"})


def run_server_case(case, app, args, matches_time):
    name = case["id"]
    entry = app / "index.bhb"
    with running_server(app, args) as (proc, port):
        def fetch(**kwargs):
            return request(port, args.timeout, **kwargs)

        if name == "sqlite.concurrent_writers_both_succeed":
            path = app / "data/sqlite/app.db"
            path.parent.mkdir()
            with contextlib.closing(sqlite3.connect(path)) as db:
                db.execute("CREATE TABLE t (v INTEGER)")
            start = threading.Barrier(2, timeout=args.timeout)

            def write():
                start.wait()
                return fetch()

            with concurrent.futures.ThreadPoolExecutor(2) as pool:
                results = [pool.submit(write) for _ in range(2)]
                for result in results:
                    if problem := check_response(result.result(), case["expect"]):
                        return problem
            with contextlib.closing(sqlite3.connect(path)) as db:
                rows = db.execute("SELECT v FROM t").fetchall()
                if rows != [(1,), (1,)]:
                    return f"expected two committed writes, received {rows!r}"
            return None
        if name == "serve.listens_on_localhost_only":
            sockets = subprocess.run(["lsof", "-nP", "-a", "-p", str(proc.pid), "-iTCP", "-sTCP:LISTEN", "-Fn"],
                                     capture_output=True, timeout=args.timeout, check=True)
            addresses = [s[1:] for s in sockets.stdout.decode().splitlines() if s.startswith("n")]
            if addresses != [f"127.0.0.1:{port}"]:
                return f"unexpected listening addresses {addresses}"
            return None
        if name == "serve.edits_take_effect_without_restart":
            for contents in ("old", "new"):
                entry.write_text(contents)
                if problem := check_response(fetch(), {"output": contents}):
                    return problem
            return None
        if name == "isolation.no_state_between_requests":
            for _ in range(2):
                if problem := check_response(fetch(), {"output": case["expect"]["output_each_time"]}):
                    return problem
            return None
        if name in ("isolation.slow_request_does_not_block_others", "isolation.crashed_request_leaves_server_running"):
            return concurrent_requests(app, fetch, proc, "crashed" in name, args.timeout)
        if name == "limits.parser_never_crashes_the_process":
            source = "<?php echo ['a'=>1]['a'];"
            for text in [source[:i] for i in range(len(source))] + ["<?php echo '", "<?=", "<?=" + "(" * 6000]:
                entry.write_text(text)
                status, body, _ = fetch()
                if status not in (200, 500) or status == 500 and (b"worker-error" in body or b"line 1" not in body):
                    return f"unexpected response to {text[:50]!r}: {status}, {body[:200]!r}"
            return None
        if "requests" in case:
            for item in case["requests"]:
                spec = dict(item)
                expected = spec.pop("expect")
                if problem := check_response(fetch(**spec), expected):
                    return f"{spec}: {problem}"
            return None
        spec = dict(case.get("request", {}))
        if name == "http.too_many_input_variables_refused":
            spec.update(body="&".join(f"a{i}=1" for i in range(2000)),
                        headers={"Content-Type": "application/x-www-form-urlencoded"})
        elif name == "http.fields_nested_too_deeply_refused":
            spec.update(path="/index.bhb?a" + "[k]" * 65 + "=1")
        expect = case["expect"]
        started = int(time.time())
        result = fetch(**spec)
        if "output_matches" in expect and not matches_time(expect["output_matches"], result[1], started):
            return f"expected {expect['output_matches']}, received {result[1][:300]!r}"
        if name == "serve.source_never_sent_as_text" and result[0] == 404:
            expect = dict(expect, status=404)
        if "error" in expect:
            expect = dict(expect, status=500)
        return check_response(result, expect)
