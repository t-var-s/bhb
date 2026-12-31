"""Run with uv run tests/file_access.py after building BHB."""

import argparse
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import subprocess
import tempfile
from threading import Event


BHB = Path(__file__).resolve().parents[1] / "build/bhb"
BLOCKED = "path-outside-data-directory"
REFUSALS = {BLOCKED, "file-not-found", "file-error"}


def run(app, code, output=b"", errors=(), data=None):
    entry = app / "index.bhb"
    entry.write_text("<?php " + code)
    command = [BHB, "run", entry]
    if data:
        command.extend(["--data", data])
    result = subprocess.run(command, capture_output=True, timeout=5)
    if result.returncode == 0:
        assert output is not None and result.stdout == output and not result.stderr, (code, result)
        return True
    assert result.returncode == 1 and not result.stdout, (code, result)
    assert any(f": {error}: ".encode() in result.stderr for error in errors), (code, result)
    if not (app / "data").exists() and data is None:
        assert b"--data" in result.stderr, result.stderr
    if BLOCKED.encode() in result.stderr:
        assert str(data or app / "data").encode() in result.stderr, result.stderr
    return False


def checks(app, outside):
    data = app / "data"
    run(app, "file_exists('missing');", None, {"file-error"})
    data.symlink_to(outside)
    run(app, "echo file_put_contents('chosen', 'x');", b"1")
    assert (outside / "chosen").read_bytes() == b"x"
    (outside / "chosen").unlink()
    data.rename(app / "link-to-outside")
    data.mkdir()
    run(app, """file_put_contents("written.bhb", "<?php echo 'ran';");""")
    run(app, "include 'data/written.bhb';", None, {"include-from-data-directory"})
    run(app, "echo file_put_contents('separate', 'yes');", b"3", data=outside)
    assert (outside / "separate").read_bytes() == b"yes" and not (data / "separate").exists()
    (data / "hard").hardlink_to(outside / "separate")
    os.mkfifo(data / "fifo")
    (data / "link").symlink_to(outside)
    (data / "dangling").symlink_to(outside / "missing")
    for name in ("hard", "link/separate", "dangling", "fifo"):
        for code in ("file_exists('{}');", "file_get_contents('{}');", "file_put_contents('{}','x');", "unlink('{}');"):
            run(app, code.format(name), None, {"file-error" if name == "fifo" else BLOCKED})
    assert (outside / "separate").read_bytes() == b"yes" and not (outside / "missing").exists()
    with (data / "large").open("wb") as file:
        file.truncate(1 << 30)
    run(app, "file_get_contents('large');", None, {"memory-limit"})
    run(app, """
        $db=new PDO('sqlite:rollback.db');
        $db->prepare('CREATE TABLE t(v INTEGER UNIQUE)')->execute();
        $q=$db->prepare('INSERT INTO t VALUES (?)');
        $db->beginTransaction();
        $q->execute([1]);
        try { $q->execute([1]); } catch (PDOException $e) { echo $e->getCode(); }
        $q->execute([2]);
    """, b"23000")
    run(app, """
        $db=new PDO('sqlite:rollback.db');
        $q=$db->prepare('SELECT count(*) AS n FROM t');
        $q->execute();
        echo $q->fetch(PDO::FETCH_ASSOC)['n'];
    """, b"0")
    database_checks(app, data, outside)


def database_checks(app, data, outside):
    folder = data / "sqlite"
    database = folder / "App.db"
    with sqlite3.connect(database) as db:
        db.execute("create table t(v)")
    db.close()
    original = database.read_bytes()
    run(app, """
        $values=[];
        for ($i=0; $i<1000; $i++) {
            try { $values[]=file_put_contents('sqlite/App.db', 'bad'); } catch (RuntimeException) {}
            try { $values[]=min(1, max([])); } catch (ValueError) {}
        }
        echo array_count($values), file_get_contents('written.bhb');
    """, b"0<?php echo 'ran';")
    spellings = [name for name in ("sqlite", "SQLite", "SQLITE", "\u017fqlite") if (data / name).is_dir()]
    assert "sqlite" in spellings
    for spelling in spellings:
        for name in ("App.db", "app.DB", "next.db"):
            for suffix in ("", "-wal", "-shm", "-journal", "-WAL"):
                path = f"{spelling}/{name}{suffix}"
                for code in ("file_put_contents('{}','x');", "file_put_contents('{}','x',FILE_APPEND);",
                             "file_delete('{}');", "file_get_contents('{}');", "file_exists('{}');"):
                    run(app, code.format(path), None, {"file-error"})
                assert database.read_bytes() == original
        run(app, f"file_put_contents('{spelling}','x');", None, {"file-error"})
    assert {path.name for path in folder.iterdir()} == {"App.db", "rollback.db"}
    run(app, "echo file_put_contents('App.db-wal', 'x'), unlink('App.db-wal');", b"11")
    folder.rename(data / "parked")
    folder.symlink_to(outside)
    run(app, "$db = new PDO('sqlite:linked.db');", None, {BLOCKED})
    folder.unlink()
    (data / "SQLITE").write_bytes(b"x")
    if case_insensitive_disk := folder.exists():
        run(app, "$db = new PDO('sqlite:blocked.db');", None, {BLOCKED})
    else:
        run(app, "$db = new PDO('sqlite:blocked.db');")
        assert folder.is_dir() and not any(folder.iterdir())
        folder.rmdir()
    (data / "SQLITE").unlink()
    (data / "parked").rename(folder)
    assert not any(path.name.endswith(".db") for path in outside.iterdir())
    assert database.read_bytes() == original


def swap(stop, target, outside, directory):
    parked = target.with_name("parked")
    link = target.with_name("symlink")
    swaps = 0
    while not stop.is_set():
        try:
            target.rename(parked)
        except FileNotFoundError:
            assert not directory
        if not link.is_symlink():
            link.symlink_to(outside)
        link.rename(target)
        try:
            target.rename(link)
        except FileNotFoundError:
            assert not directory
        if not parked.exists():
            parked.write_bytes(b"inside")
        parked.rename(target)
        swaps += 1
    return swaps


def race(app, outside, directory, iterations):
    data = app / "data"
    data.mkdir(parents=True)
    target = data / "target"
    if directory:
        target.mkdir()
    inside = target / "file" if directory else target
    inside.write_bytes(b"inside")
    outside.mkdir()
    sentinel = outside / "file"
    sentinel.write_bytes(b"outside")
    original = sentinel.stat()
    path = inside.relative_to(data)
    operations = [
        (f"echo file_get_contents('{path}');", b"inside"),
        (f"echo file_put_contents('{path}', 'inside');", b"6"),
        (f"echo unlink('{path}');", b"1"),
    ]
    if directory:
        operations.append(("echo file_put_contents('target/new', 'inside');", b"6"))
    stop = Event()
    successes = 0
    with ThreadPoolExecutor(max_workers=1) as pool:
        worker = pool.submit(swap, stop, target, outside if directory else sentinel, directory)
        try:
            for _ in range(iterations):
                for code, output in operations:
                    successes += run(app, code, output, REFUSALS)
                    assert sentinel.read_bytes() == b"outside"
                    assert sentinel.stat().st_ino == original.st_ino and sentinel.stat().st_mtime_ns == original.st_mtime_ns
                    assert list(outside.iterdir()) == [sentinel]
        finally:
            stop.set()
            swaps = worker.result()
    assert swaps > 0 and successes > 0
    print(f"{app.name}: {swaps} swaps, {successes} successes, {iterations * len(operations) - successes} safe errors")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, default=200)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="bhb-files-") as tmp:
        root = Path(tmp)
        app = root / "checks"
        outside = root / "outside"
        app.mkdir()
        outside.mkdir()
        checks(app, outside)
        for directory in (False, True):
            label = "directory" if directory else "leaf"
            race(root / label, outside / label, directory, args.iterations)


if __name__ == "__main__":
    main()
