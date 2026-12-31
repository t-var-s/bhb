"""Compare the Blood search host with Bloodbook and edit its rule while it runs: examples/search/README.md"""

import contextlib
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST = ROOT / "build/bloodbook-search"
BHB = ROOT / "build/bhb"
RULE = ROOT / "examples/search/rules/search.bhb"

QUERIES = ["", "?q=Ana", "?q=Ana&sort=company", "?q=Ana&sort=recent&page=2", "?q=+silva+", "?q=Ana+Silva",
           "?sort=company&page=3", "?sort=bogus", "?page=0", "?page=abc", "?page=0000002", "?page=99999999",
           "?q=%C3%89vora&sort=recent", "?q=nobody-matches", "?q[]=x", "?page[]=2", "?q=a&q=Ana"]

COMPANY_DEFAULT = RULE.read_text().replace("$sort = $fields['sort'] ?? 'name';",
                                           "$sort = $fields['sort'] ?? ($term === '' ? 'name' : 'company');")


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def fetch(port, query):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/{query}", timeout=15) as reply:
            return reply.status, reply.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


@contextlib.contextmanager
def server(command, port, log):
    proc = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=log, start_new_session=True)
    try:
        for _ in range(100):
            with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", port), timeout=0.2):
                break
            time.sleep(0.05)
        else:
            raise RuntimeError(f"{command[0]} did not start")
        yield proc
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("pass", message)


def edit(path, text):
    time.sleep(0.01)
    path.write_text(text)


def main():
    rows = int(sys.argv[1]) if len(sys.argv) > 1 else 10_000
    with tempfile.TemporaryDirectory(prefix="bhb-search-") as directory:
        folder = Path(directory)
        subprocess.run(["uv", "run", ROOT / "bench/crud.py", "--seed", folder / "data", "--rows", str(rows)], check=True)
        rule = folder / "rules/search.bhb"
        rule.parent.mkdir()
        shutil.copy(RULE, rule)
        host_port, bhb_port = free_port(), free_port()
        host_log = (folder / "host.log").open("w+")
        with server([HOST, folder / "data/sqlite/bloodbook.db", rule, "--port", str(host_port)], host_port, host_log), \
                server([BHB, "serve", ROOT / "bench/crud/bhb", "--data", folder / "data", "--port", str(bhb_port)],
                       bhb_port, subprocess.DEVNULL):
            for query in QUERIES:
                check(fetch(host_port, query) == fetch(bhb_port, query), f"/api/{query} matches Bloodbook")

            started = time.perf_counter()
            edit(rule, COMPANY_DEFAULT)
            reply = fetch(host_port, "?q=Ana")
            elapsed = (time.perf_counter() - started) * 1000
            check(reply == fetch(bhb_port, "?q=Ana&sort=company"), f"after an edit ?q=Ana sorts by company ({elapsed:.1f} ms)")
            for query in ["", "?q=Ana&sort=name", "?q=Ana&sort=recent", "?sort=company"]:
                check(fetch(host_port, query) == fetch(bhb_port, query), f"after the edit /api/{query} is unchanged")

            edit(rule, "<?php\nfunction search_plan($fields) { return [ }\n")
            check(fetch(host_port, "?q=Ana") == fetch(bhb_port, "?q=Ana&sort=company"), "a syntax error keeps the previous rule serving")

            edit(rule, "<?php\nfunction search_plan($fields) { return ['term' => '', 'sort' => 'id; DROP TABLE contacts', 'page' => 1]; }\n")
            check(fetch(host_port, "?q=Ana")[0] == 500, "the host refuses a sort key outside its list")
            edit(rule, "<?php\nfunction search_plan($fields) { return ['term' => '', 'sort' => 'name', 'page' => 10000000]; }\n")
            check(fetch(host_port, "")[0] == 500, "the host refuses a page beyond its limit")
            edit(rule, "<?php\nfunction search_plan($fields) { echo 'read'; $db = new PDO('sqlite:bloodbook.db'); return []; }\n")
            check(fetch(host_port, "")[0] == 500, "a rule that opens the database is refused before it runs")
            edit(rule, "<?php\nfunction search_plan($fields) { while (true) {} }\n")
            check(fetch(host_port, "")[0] == 500, "a rule that never returns stops at the step limit")

            edit(rule, COMPANY_DEFAULT)
            check(fetch(host_port, "?q=Ana") == fetch(bhb_port, "?q=Ana&sort=company"), "a valid edit recovers without a restart")
            check(fetch(bhb_port, "")[1] == fetch(host_port, "")[1], "the database is unchanged")
        host_log.seek(0)
        log = host_log.read()
        check("syntax-error" in log and "still serving the previous rule" in log, "the host logged the syntax error")
        check("permission-denied" in log and "step-limit" in log, "the host logged the refused rules")


if __name__ == "__main__":
    main()
