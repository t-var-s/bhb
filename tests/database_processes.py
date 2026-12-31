"""Exercise database process recovery and isolation against the release server."""

import concurrent.futures
import contextlib
import os
import re
import signal
import sqlite3
import stat
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

from server import request, running_server


def slots(proc):
    processes = subprocess.run(["ps", "-A", "-ww", "-o", "pid=,ppid=,args="],
                               capture_output=True, text=True, timeout=2)
    return {int(slot): (int(pid), Path(folder)) for pid, folder, slot in
            re.findall(rf"(?m)^\s*(\d+)\s+{proc.pid}\s.*--bhb-database-v1 (\S+)/(\d+) ", processes.stdout)}


def wait_for(check):
    end = time.monotonic() + 3
    while time.monotonic() < end:
        if result := check():
            return result
        time.sleep(.01)
    raise AssertionError(f"timed out waiting for {check}")


def seed(file, value):
    with contextlib.closing(sqlite3.connect(file)) as db:
        db.execute("CREATE TABLE t(v INTEGER)")
        db.execute("INSERT INTO t VALUES (?)", (value,))
        db.execute("CREATE TABLE nums(n INTEGER)")
        db.executemany("INSERT INTO nums VALUES (?)", ((i,) for i in range(3000)))
        db.commit()


def integrity(file):
    with contextlib.closing(sqlite3.connect(file)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]


def writer_admission(app, args):
    source = app.parent / "operator.db"
    seed(source, 5)
    with contextlib.closing(sqlite3.connect(source)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        root = db.execute("SELECT rootpage FROM sqlite_schema WHERE name='nums'").fetchone()[0]
        offset = (root - 1) * db.execute("PRAGMA page_size").fetchone()[0]
    good = source.read_bytes()
    damaged = bytearray(good)
    assert damaged[offset] in (5, 13)
    damaged[offset] ^= 0x80
    file = app / "data/sqlite/check.db"
    replacement = file.with_name("replacement.db")
    file.write_bytes(good)
    (app / "check.bhb").write_text("<?php $db=new PDO('sqlite:check.db');"
                                   "$db->prepare('UPDATE t SET v=v+1')->execute();echo 'ok';")

    def update(port, refused=False):
        status, body, _ = request(port, args.timeout, path="/check.bhb")
        if refused:
            assert status == 500 and b"database-error" in body and b"corrupt" in body, (status, body)
        else:
            assert (status, body) == (200, b"ok"), (status, body)

    with running_server(app, args) as (_, port):
        update(port)
        replacement.write_bytes(damaged)
        replacement.replace(file)
        update(port, refused=True)
        update(port, refused=True)
    with running_server(app, args) as (_, port):
        update(port, refused=True)
        replacement.write_bytes(good)
        replacement.replace(file)
        update(port)
        update(port)
    integrity(file)
    with contextlib.closing(sqlite3.connect(file)) as db:
        assert db.execute("SELECT v FROM t").fetchone() == (7,)
    print("pass full writer admission on replacement and restart", flush=True)


def exercise(app):
    args = SimpleNamespace(bhb=Path(__file__).resolve().parents[1] / "build/bhb", timeout=35)
    file = app / "data/sqlite/app.db"
    file.parent.mkdir(parents=True)
    writer_admission(app, args)
    seed(file, 5)
    pages = {
        "read": "$q=$db->prepare('SELECT sum(v) AS n FROM t');$q->execute();echo $q->fetch(PDO::FETCH_ASSOC)['n'];",
        "write": "$db->prepare('INSERT INTO t VALUES(1)')->execute();echo 'ok';",
        "hold": """$db->beginTransaction();$db->prepare('INSERT INTO t VALUES(20)')->execute();
                    file_put_contents('held','yes');while(!file_exists('release')){} $db->commit();""",
        "rollback": "$db->beginTransaction();$db->prepare('INSERT INTO t VALUES(9)')->execute();exit;",
        "counters": """$db->beginTransaction();
                       $q=$db->prepare('CREATE TABLE copy(id INTEGER PRIMARY KEY)');
                       echo $q->rowCount(),':',$db->lastInsertId();
                       $q->execute();echo '|',$q->rowCount(),':',$db->lastInsertId();
                       foreach (['INSERT INTO t(rowid,v) VALUES(2,3) ON CONFLICT DO UPDATE SET v=3',
                                 'INSERT INTO t(rowid,v) VALUES(2,4) ON CONFLICT DO NOTHING',
                                 'INSERT INTO copy VALUES(1),(2)', 'CREATE TABLE after_insert(v)',
                                 'DELETE FROM copy WHERE id=9'] as $sql) {
                           $q=$db->prepare($sql);$q->execute();echo '|',$q->rowCount(),':',$db->lastInsertId();
                       }
                       $db->rollBack();echo '|',$db->lastInsertId();""",
        "reuse": """$q=$db->prepare('UPDATE t SET v=0 WHERE 0');$q->execute();
                    echo $q->rowCount(),':',$db->lastInsertId();
                    $other=new PDO('sqlite:app.db');
                    try { $other->prepare('UPDATE t SET v=0 WHERE 0'); }
                    catch (PDOException $e) { echo '|open refused'; }""",
        "savepoint": """$db->prepare('SAVEPOINT outer_save')->execute();
                        $db->prepare('INSERT INTO t VALUES (90)')->execute();
                        $db->prepare('SAVEPOINT inner_save')->execute();""",
        "schema": """$q=$db->prepare('SELECT x FROM external_table');$q->execute();
                     echo $q->fetch(PDO::FETCH_ASSOC)['x'];""",
        "view": """$db->prepare('SELECT * FROM external_view')->execute();""",
        "two": """$db->beginTransaction();$db->prepare('INSERT INTO t VALUES (9)')->execute();
                  $other=new PDO('sqlite:app.db');$q=$other->prepare('SELECT sum(v) as n FROM t');$q->execute();
                  echo $q->fetch(PDO::FETCH_ASSOC)['n'],'|',$other->lastInsertId();""",
        "error": "$db->beginTransaction();$db->prepare('INSERT INTO t VALUES (9)')->execute();echo $missing;",
        "create": """$db=new PDO('sqlite:removed.db');$db->prepare('CREATE TABLE t(v)')->execute();
                     $db->prepare('INSERT INTO t VALUES (1)')->execute();echo 'new';""",
        "checkpoint": """$db=new PDO('sqlite:shutdown.db');$db->prepare('CREATE TABLE t(v)')->execute();
                         $db->prepare('INSERT INTO t VALUES (7)')->execute();echo 'stored';""",
        "long": "$db->prepare('SELECT sum(a.n+b.n+c.n) FROM nums a CROSS JOIN nums b CROSS JOIN nums c')->execute();",
    }
    for name, body in pages.items():
        (app / f"{name}.bhb").write_text("<?php $db=new PDO('sqlite:app.db');" + body)
    with running_server(app, args) as (proc, port):
        def fetch(page, output=None, code=200):
            status, body, _ = request(port, args.timeout, path=f"/{page}.bhb")
            assert status == code and (output is None or body == output), (page, status, body[:300])
            return body

        def restarted(pid):
            wait_for(lambda: (current := slots(proc)).get(0) and current[0][0] != pid and
                     (folder / "0").is_socket() and len(current) == 8)

        initial = slots(proc)
        assert sorted(initial) == list(range(8)), initial
        pid, folder = initial[0]
        assert stat.S_IMODE(folder.stat().st_mode) == 0o700
        assert all(stat.S_IMODE((folder / str(i)).stat().st_mode) == 0o600 for i in initial)
        fetch("write", b"ok")
        fresh = subprocess.check_output([args.bhb, "run", app / "counters.bhb"], timeout=5)
        assert fresh == b"0:0|0:0|1:0|0:0|2:2|2:2|0:2|2", fresh
        mode = stat.S_IMODE(file.stat().st_mode)
        file.chmod(0o400)
        try:
            fetch("counters", fresh)
            for _ in range(2):
                fetch("reuse", b"0:0|open refused")
        finally:
            file.chmod(mode)
        assert slots(proc)[0][0] == pid
        print("pass fresh PDO counters and reuse of the open writer", flush=True)

        fetch("savepoint", b"")
        fetch("read", b"6")
        with contextlib.closing(sqlite3.connect(file)) as db:
            db.execute("CREATE TABLE external_table AS SELECT 42 AS x")
        fetch("schema", b"42")
        with contextlib.closing(sqlite3.connect(file)) as db:
            db.execute("CREATE VIEW external_view AS SELECT total_changes()")
        assert b"unsupported-feature" in fetch("view", None, 500)
        with contextlib.closing(sqlite3.connect(file)) as db:
            db.execute("DROP VIEW external_view")
        print("pass savepoint cleanup and schema refresh", flush=True)

        fetch("two", b"6|0")
        assert b"undefined-variable" in fetch("error", None, 500)
        fetch("rollback", b"")
        fetch("read", b"6")
        assert slots(proc)[0][0] == pid
        print("pass session cleanup and private sockets", flush=True)

        os.kill(pid, signal.SIGKILL)
        restarted(pid)
        fetch("read", b"6")
        integrity(file)
        print("pass idle SIGKILL and committed WAL recovery", flush=True)

        pid = slots(proc)[0][0]
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            held = pool.submit(fetch, "hold", None, 500)
            wait_for((app / "data/held").exists)
            os.kill(pid, signal.SIGKILL)
            (app / "data/release").touch()
            assert b"database-error" in held.result()
        restarted(pid)
        fetch("read", b"6")
        integrity(file)
        print("pass SIGKILL in transaction", flush=True)

        assert len(list(folder.iterdir())) == 8
        pid = slots(proc)[0][0]
        with concurrent.futures.ThreadPoolExecutor(1) as pool:
            (app / "hold.bhb").write_text((app / "hold.bhb").read_text().replace("held", "again").replace("release", "resume"))
            held = pool.submit(fetch, "hold", None, 500)
            wait_for((app / "data/again").exists)
            worker = subprocess.check_output(["pgrep", "-P", str(proc.pid), "-f", "bhb-worker-v1"], timeout=2)
            os.kill(int(worker), signal.SIGKILL)
            assert b"worker-error" in held.result()
        restarted(pid)
        fetch("read", b"6")
        integrity(file)
        print("pass killed request process and rollback", flush=True)

        fetch("write", b"ok")
        other = file.with_name("new.db")
        seed(other, 50)
        other.replace(file)
        fetch("read", b"50")
        integrity(file)
        assert len(list(file.parent.glob(".bhb-replaced-*/app.db-wal"))) == 1
        print("pass replacement and preservation of old WAL", flush=True)

        fetch("create", b"new")
        removed = file.with_name("removed.db")
        removed.rename(file.with_name("retired.db"))
        fetch("create", b"new")
        integrity(removed)
        print("pass recreation after removal", flush=True)

        barrier = threading.Barrier(8, timeout=5)

        def insert(_):
            barrier.wait()
            fetch("write", b"ok")

        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            list(pool.map(insert, range(8)))
        fetch("read", b"58")
        integrity(file)
        with contextlib.closing(sqlite3.connect(file)) as db:
            assert db.execute("SELECT count(*) FROM t WHERE v=1").fetchone() == (8,)
        print("pass eight simultaneous inserts", flush=True)

        start = time.monotonic()
        body = fetch("long", None, 500)
        elapsed = time.monotonic() - start
        assert elapsed < 31 and (b"time-limit" in body or b"query exceeds resource limit" in body), (elapsed, body[:300])
        fetch("read", b"58")
        print(f"pass runaway query in {elapsed:.2f}s", flush=True)

        pid = slots(proc)[0][0]
        os.kill(pid, signal.SIGSTOP)
        (app / "plain.bhb").write_text("<?php echo 'ok';")
        fetch("plain", b"ok")
        start = time.monotonic()
        body = fetch("read", None, 500)
        elapsed = time.monotonic() - start
        assert 23 < elapsed < 30 and b"time-limit" in body, (elapsed, body[:300])
        restarted(pid)
        fetch("read", b"58")
        print(f"pass stalled database deadline and restart in {elapsed:.2f}s", flush=True)

        fetch("checkpoint", b"stored")
        assert file.with_name("shutdown.db-wal").exists()

    assert not folder.exists()
    with contextlib.closing(sqlite3.connect(file.with_name("shutdown.db").as_uri() + "?immutable=1", uri=True)) as db:
        assert db.execute("SELECT v FROM t").fetchall() == [(7,)]
    assert subprocess.run(["pgrep", "-f", f"bhb-database-v1 {folder}/"], timeout=2).returncode == 1
    integrity(file)
    print("pass SIGTERM shutdown and integrity")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="bhb-database-") as directory:
        exercise(Path(directory).resolve() / "app")
