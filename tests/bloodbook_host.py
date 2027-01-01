"""Check the Bloodbook host against Bloodbook, edit its rules while it runs and exercise proposed edits: examples/bloodbook/README.md"""

import contextlib
import json
import sqlite3
import urllib.parse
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
HOST = ROOT / "build/bloodbook-host"
BHB = ROOT / "build/bhb"
RULES = ROOT / "examples/bloodbook/rules"
RULE = RULES / "search.bhb"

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
    return call(port, f"/api/{query}")


def call(port, path, body=None, headers=None):
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=body, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=15) as reply:
            return reply.status, reply.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def contact(port, number):
    status, body = call(port, f"/contacts/{number}")
    assert status == 200, (status, body)
    return json.loads(body)


def preview(port, number, fields):
    status, body = call(port, f"/contacts/{number}/preview", urllib.parse.urlencode(fields).encode())
    return status, json.loads(body) if body.startswith(b"{") else body


def apply(port, number, proposal, role="editor"):
    status, body = call(port, f"/contacts/{number}/apply", json.dumps(proposal).encode(), {"X-Bloodbook-Role": role})
    return status, json.loads(body) if body.startswith(b"{") else body


def form(card, **changes):
    fields = {key: card["contact"][key] for key in ("name", "company", "email", "phone")}
    fields.update(changes)
    return fields


def check_edits(port, folder, rule):
    database = folder / "data/sqlite/bloodbook.db"
    before = contact(port, 7)
    status, shown = preview(port, 7, form(before, company="Orbit Labs", phone="+351 210 999 007"))
    check(status == 200 and shown["diff"] == {"company": {"from": before["contact"]["company"], "to": "Orbit Labs"},
                                               "phone": {"from": before["contact"]["phone"], "to": "+351 210 999 007"}},
          "a preview shows exactly the proposed changes")
    check(contact(port, 7) == before, "a preview changes nothing")
    proposal = shown["proposal"]
    for revision in (-1, 2**63 - 1):
        check(apply(port, 7, dict(proposal, revision=revision))[0] == 422 and contact(port, 7) == before,
              f"revision {revision} is refused without changing the contact")
    check(apply(port, 7, dict(proposal, revision=2**63 - 2))[0] == 409 and contact(port, 7) == before,
          "the largest incrementable revision still goes through the stale check")
    check(call(port, "/contacts/7/apply", json.dumps(proposal).encode(),
               {"Host": "localhost.example", "X-Bloodbook-Role": "editor"})[0] == 400 and contact(port, 7) == before,
          "the host rejects a foreign Host before applying a change")
    check(apply(port, 7, proposal, role="viewer")[0] == 403 and contact(port, 7) == before, "a viewer cannot apply a proposal")
    status, reply = apply(port, 7, proposal)
    after = contact(port, 7)
    check(status == 200 and reply == {"applied": True, "revision": 1} and after["contact"]["company"] == "Orbit Labs"
          and after["contact"]["revision"] == 1, "an editor applies the previewed proposal")
    check(apply(port, 7, proposal) == (200, {"applied": False, "already_applied": True, "revision": 1}) and contact(port, 7) == after,
          "retrying an applied proposal changes nothing")

    base = contact(port, 8)
    first = preview(port, 8, form(base, name="Ana Rocha"))[1]["proposal"]
    second = preview(port, 8, form(base, name="Bea Rocha"))[1]["proposal"]
    check(apply(port, 8, first)[0] == 200, "the first of two concurrent proposals applies")
    check(apply(port, 8, second) == (409, {"error": "stale", "revision": 1}) and contact(port, 8)["contact"]["name"] == "Ana Rocha",
          "the second concurrent proposal is stale and changes nothing")

    base = contact(port, 9)
    clash = {"id": 9, "revision": base["contact"]["revision"], "changes": {"company": "Mosaic Two"},
             "notes": ["This note must roll back too.", base["notes"][0]]}
    status, reply = apply(port, 9, clash)
    check(status == 409 and reply["error"] == "duplicate-note" and contact(port, 9) == base,
          "a duplicate note rolls back earlier notes, field changes and the revision")

    revision = base["contact"]["revision"]
    invalid = [
        ({"id": 10, "revision": revision, "changes": {}, "notes": []}, "a proposal for another contact"),
        ({"id": 9, "revision": revision, "changes": {"revision": 5}, "notes": []}, "a change to the revision"),
        ({"id": 9, "revision": revision, "changes": {"name": " "}, "notes": []}, "an empty name"),
        ({"id": 9, "revision": revision, "changes": {"phone": "x" * 161}, "notes": []}, "a field over 160 bytes"),
        ({"id": 9, "revision": revision, "changes": {}, "notes": ["n"] * 6}, "more than five notes"),
        ({"id": 9, "revision": revision, "changes": {}}, "missing notes"),
    ]
    for proposal, label in invalid:
        check(apply(port, 9, proposal)[0] == 422 and contact(port, 9) == base, f"the host refuses {label}")

    status, reply = preview(port, 9, form(base, email="not an email", name=""))
    check(status == 422 and set(reply["errors"]) == {"name", "email"}, "the rule reports invalid fields")

    original = rule.read_text()
    edit(rule, original.replace("'notes' => []", """'notes' => [
        'Company changed from ' . $contact['company'] . ' to ' . $changes['company'] . '.'
    ]"""))
    old_company = base["contact"]["company"]
    for company in ["Quay Studio", old_company]:
        current = contact(port, 9)
        status, shown = preview(port, 9, form(current, company=company))
        check(status == 200 and apply(port, 9, shown["proposal"])[0] == 200,
              f"the company rule records a change to {company}")
    before = contact(port, 9)
    status, shown = preview(port, 9, form(before, company="Quay Studio"))
    check(status == 200 and shown["proposal"]["notes"] == [f"Company changed from {old_company} to Quay Studio."],
          "the rule can propose a note that already exists")
    status, reply = apply(port, 9, shown["proposal"])
    check(status == 409 and reply["error"] == "duplicate-note" and "unique" in reply["message"]
          and contact(port, 9) == before, "a repeated company change explains the note conflict and preserves the contact")

    edit(rule, original.replace("'notes' => []", "'notes' => ['Edited through the Bloodbook host.']"))
    status, shown = preview(port, 9, form(base, phone="+351 210 999 009"))
    check(status == 200 and shown["proposal"]["notes"] == ["Edited through the Bloodbook host."], "an edited rule proposes a note")
    check(apply(port, 9, shown["proposal"])[0] == 200 and contact(port, 9)["notes"][-1] == "Edited through the Bloodbook host.",
          "the host applies the note with the change")
    edit(rule, original.replace("'revision' => $contact['revision']", "'revision' => $contact['revision'] + 1"))
    check(preview(port, 9, form(base, phone="+351 210 999 010"))[0] == 500, "the host refuses a proposal for another revision")
    edit(rule, original.replace("$changes = [];", "$changes = ['secret' => file_get_contents('bloodbook.db')];"))
    check(preview(port, 9, form(base))[0] == 500, "a rule that reads files is refused before it runs")
    edit(rule, original)
    with contextlib.closing(sqlite3.connect(database)) as db:
        check(db.execute("PRAGMA integrity_check").fetchone()[0] == "ok", "the database passes its integrity check")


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
        shutil.copytree(RULES, folder / "rules")
        rule = folder / "rules/search.bhb"
        host_port, bhb_port = free_port(), free_port()
        host_log = (folder / "host.log").open("w+")
        with server([HOST, folder / "data/sqlite/bloodbook.db", folder / "rules", "--port", str(host_port)], host_port, host_log), \
                server([BHB, "serve", ROOT / "bench/crud/bhb", "--data", folder / "data", "--port", str(bhb_port)],
                       bhb_port, subprocess.DEVNULL):
            check(call(host_port, "/api/", headers={"Host": f"LOCALHOST:{host_port}"})[0] == 200,
                  "the host accepts localhost with a port")
            check(call(host_port, "/api/", headers={"Host": "127.0.0.1.example"})[0] == 400,
                  "the host refuses a foreign name")
            fields = b"q=x&" * 999 + b"q=Ana"
            check(call(host_port, "/api/?" + fields.decode()) == fetch(host_port, "?q=Ana"),
                  "the last of 1000 repeated search fields wins")
            check(call(host_port, "/api/?" + fields.decode() + "&q=y")[0] == 400,
                  "repeated search fields count toward the limit")
            card = contact(host_port, 7)
            fields = {f"x{i}": "v" for i in range(996)}
            fields.update(form(card, company="Orbit Labs"))
            check(preview(host_port, 7, fields)[0] == 200, "a preview accepts 1000 fields")
            fields["extra"] = "v"
            check(preview(host_port, 7, fields)[0] == 400 and contact(host_port, 7) == card,
                  "a preview refuses 1001 fields and leaves the host serving")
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
            check_edits(host_port, folder, folder / "rules/edit.bhb")
        host_log.seek(0)
        log = host_log.read()
        check("syntax-error" in log and "still serving the previous version" in log, "the host logged the syntax error")
        check("permission-denied" in log and "step-limit" in log, "the host logged the refused rules")


if __name__ == "__main__":
    main()
