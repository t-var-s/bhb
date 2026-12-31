"""Prepare agent trial workspaces for the Bloodbook host and check their results: bench/trials/README.md

uv run bench/trials/trials.py setup TRIAL FOLDER PORT
uv run bench/trials/trials.py accept TRIAL FOLDER PORT
uv run bench/trials/trials.py stop FOLDER
"""

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TRIALS = ("company-order", "short-terms", "company-policy", "short-terms-blood")
SEARCHES = ["", "?page=2", "?q=Ana", "?q=Ana&sort=name", "?q=Ana&sort=company", "?q=Ana&sort=recent", "?q=Ana&sort=bogus",
            "?q=Al", "?q=Al&sort=name", "?q=Al&sort=company", "?q=Al&sort=recent", "?q=A&sort=recent", "?q=Ana&sort=company&page=2"]

WORKSPACE = """Workspace {
    members: ["bhb", "app"]
    toolchain: "0.0.26"
    grants: [
        Grant { via: ["http", "schedule"], caps: [.Clock] }
        Grant { via: ["http", "tls"], caps: [.Fs] }
        Grant { via: ["http", "tls.io"], caps: [.Fs, .Net] }
    ]
}
"""


def blood_wrapper():
    return f"""#!/bin/sh
export BLOOD_TOOLCHAIN=local BLOOD_OFFLINE=1 BLOOD_CACHE_DIR="${{BHB_CACHE_DIR:-$HOME/.cache/bhb}}/blood"
export BLOOD_PKG_OFFICIAL_REPO="{ROOT}/vendor/blood.git"
unset BLOOD_PKG_CACHE BLOOD_STD_STORE BLOOD_DB
exec "{ROOT}/toolchain/v0.0.26/blood" "$@"
"""


def get(port, query):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/{query}", timeout=15) as reply:
            return reply.status, reply.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()


def post(port, path, body, headers=None):
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=body, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=15) as reply:
            return reply.status, json.loads(reply.read())
    except urllib.error.HTTPError as error:
        text = error.read()
        return error.code, json.loads(text) if text.startswith(b"{") else text


def contact(port, number):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/contacts/{number}", timeout=15) as reply:
        return json.loads(reply.read())


def wait_for(port):
    for _ in range(100):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"nothing listens on port {port}")


def start(folder, port):
    log = (folder / "host.log").open("a")
    proc = subprocess.Popen([folder / "bin/bloodbook-host", "data/sqlite/bloodbook.db", "app/rules", "--port", str(port)],
                            cwd=folder, stdout=subprocess.DEVNULL, stderr=log, start_new_session=True)
    (folder / "host.pid").write_text(f"{proc.pid}\n")
    wait_for(port)


def setup(trial, folder, port):
    folder.mkdir(parents=True)
    (folder / "bin").mkdir()
    for name in ("bloodbook-host", "bhb", "bhb-host"):
        shutil.copy2(ROOT / "build" / name, folder / "bin" / name)
    shutil.copytree(ROOT / "examples/bloodbook", folder / "app")
    shutil.copytree(ROOT / "skills", folder / "skills")
    if trial == "short-terms-blood":
        shutil.copytree(ROOT / "src", folder / "bhb", ignore=shutil.ignore_patterns("*_tests.blood"))
        shutil.copy2(ROOT / "package.lock", folder / "package.lock")
        (folder / "workspace.blood").write_text(WORKSPACE)
        manifest = folder / "app/package.blood"
        manifest.write_text(manifest.read_text().replace('path: "../../src"', 'path: "../bhb"'))
        (folder / "blood").write_text(blood_wrapper())
        (folder / "blood").chmod(0o755)
    subprocess.run(["uv", "run", ROOT / "bench/crud.py", "--seed", folder / "data", "--rows", "2000"], check=True,
                   stdout=subprocess.DEVNULL)
    shutil.copytree(folder, folder.parent / f"{folder.name}.pristine", symlinks=True)
    start(folder, port)
    baseline = {query: get(port, query) for query in SEARCHES}
    (folder.parent / f"{folder.name}.baseline.json").write_text(json.dumps(baseline))


def stop(folder):
    pid = int((folder / "host.pid").read_text())
    for kill in (os.killpg, os.kill):
        try:
            kill(pid, signal.SIGTERM)
            return
        except ProcessLookupError:
            continue


class Checks:
    def __init__(self):
        self.results = []

    def check(self, condition, label):
        self.results.append((bool(condition), label))
        print(("pass " if condition else "FAIL ") + label)


def accept_search(port, baseline, short):
    c = Checks()
    now = {query: get(port, query) for query in SEARCHES}
    if short:
        c.check(now["?q=Al"] == now["?q=Al&sort=recent"], "a two-letter search without a sort lists newest first")
        c.check(get(port, "?q=%20A%20") == now["?q=A&sort=recent"], "a one-letter search with spaces lists newest first")
        c.check(now["?q=Ana"] == baseline["?q=Ana"], "a three-letter search is unchanged")
    else:
        c.check(now["?q=Ana"] == baseline["?q=Ana&sort=company"], "a search without a sort lists by company")
        c.check(get(port, "?q=Ana&page=2") == now["?q=Ana&sort=company&page=2"], "later pages follow company order")
        c.check(now["?q=Al"] == baseline["?q=Al&sort=company"], "a short search without a sort lists by company")
    for query in ["", "?page=2", "?q=Ana&sort=name", "?q=Ana&sort=company", "?q=Ana&sort=recent",
                  "?q=Al&sort=name", "?q=Al&sort=company", "?q=Al&sort=recent"]:
        c.check(now[query] == baseline[query], f"/api/{query} is unchanged")
    c.check(now["?q=Ana&sort=bogus"] == baseline["?q=Ana&sort=name"], "an unrecognised sort still means name order")
    c.check(get(port, "?q=Al&sort=bogus") == baseline["?q=Al&sort=name"], "an unrecognised sort with a short term means name order")
    return c


def fields(card, **changes):
    values = {key: card["contact"][key] for key in ("name", "company", "email", "phone")}
    values.update(changes)
    return urllib.parse.urlencode(values).encode()


def accept_policy(port):
    c = Checks()
    card = contact(port, 11)
    old = card["contact"]["company"]
    status, reply = post(port, "/contacts/11/preview", fields(card, company="Harbor Lights"))
    proposal = reply.get("proposal", {}) if status == 200 else {}
    c.check(status == 200 and proposal.get("changes") == {"company": "Harbor Lights", "phone": ""},
            "changing only the company clears the phone")
    c.check(proposal.get("notes") == [f"Company changed from {old} to Harbor Lights."], "changing the company adds the note")
    status, reply = post(port, "/contacts/11/preview", fields(card, company="Harbor Lights", phone="+351 220 000 011"))
    proposal = reply.get("proposal", {}) if status == 200 else {}
    c.check(status == 200 and proposal.get("changes") == {"company": "Harbor Lights", "phone": "+351 220 000 011"}
            and proposal.get("notes") == [f"Company changed from {old} to Harbor Lights."], "a new phone with a new company is kept")
    status, reply = post(port, "/contacts/11/preview", fields(card, name="Renamed Person"))
    c.check(status == 200 and reply["proposal"]["changes"] == {"name": "Renamed Person"} and reply["proposal"]["notes"] == [],
            "an edit that keeps the company is unchanged")
    status, reply = post(port, "/contacts/11/preview", fields(card))
    c.check(status == 200 and reply["proposal"]["changes"] in ({}, []) and reply["proposal"]["notes"] == [], "an unchanged form proposes nothing")
    status, reply = post(port, "/contacts/11/preview", fields(card, company="Harbor Lights", email="broken"))
    c.check(status == 422 and "email" in reply.get("errors", {}), "invalid fields still give errors")
    card = contact(port, 12)
    status, reply = post(port, "/contacts/12/preview", fields(card, company="Quay Studio"))
    if status == 200:
        status, applied = post(port, "/contacts/12/apply", json.dumps(reply["proposal"]).encode(), {"X-Bloodbook-Role": "editor"})
        after = contact(port, 12)
        c.check(status == 200 and after["contact"]["phone"] == "" and after["contact"]["company"] == "Quay Studio" and
                after["notes"][-1] == f"Company changed from {card['contact']['company']} to Quay Studio.", "the host applies the policy")
    else:
        c.check(False, "the host applies the policy")
    return c


def changed_files(folder):
    pristine = folder.parent / f"{folder.name}.pristine"
    ignore = {"host.log", "host.pid", "data", "bin", ".DS_Store"}
    changed = []
    for path in sorted(folder.rglob("*")):
        rel = path.relative_to(folder)
        if rel.parts[0] in ignore or not path.is_file() or ".blood" in rel.parts[0]:
            continue
        before = pristine / rel
        if not before.exists() or before.read_bytes() != path.read_bytes():
            changed.append(str(rel))
    for path in sorted(pristine.rglob("*")):
        rel = path.relative_to(pristine)
        if rel.parts[0] not in ignore and path.is_file() and not (folder / rel).exists():
            changed.append(f"{rel} (deleted)")
    return changed


def accept(trial, folder, port):
    baseline = {k: tuple(v) for k, v in json.loads((folder.parent / f"{folder.name}.baseline.json").read_text()).items()}
    if trial == "company-policy":
        checks = accept_policy(port)
    else:
        checks = accept_search(port, baseline, trial != "company-order")
    passed = sum(ok for ok, _ in checks.results)
    print(f"{passed}/{len(checks.results)} checks passed")
    print("changed:", ", ".join(changed_files(folder)) or "nothing")
    log = (folder / "host.log").read_text()
    print("host log mentions refused rules:", "rule refused" in log)
    return 0 if passed == len(checks.results) else 1


def main():
    command, rest = sys.argv[1], sys.argv[2:]
    if command == "stop":
        stop(Path(rest[0]))
        return 0
    trial, folder, port = rest[0], Path(rest[1]).resolve(), int(rest[2])
    if trial not in TRIALS:
        raise SystemExit(f"unknown trial {trial}")
    if command == "setup":
        setup(trial, folder, port)
        return 0
    return accept(trial, folder, port)


if __name__ == "__main__":
    raise SystemExit(main())
