"""Compare BHB CGI, PHP CGI and PHP-FPM under a private macOS Apache."""
import argparse
import contextlib
import math
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import tempfile
import time

import crud

HTTPD = '/usr/sbin/httpd'
PHP_CGI = '/opt/homebrew/bin/php-cgi'
FPM = '/opt/homebrew/sbin/php-fpm'
SIDES = ('BHB', 'php-cgi', 'static', 'ondemand')
MODULES = 'mpm_prefork unixd authz_core alias actions cgi dir env proxy proxy_fcgi'


@contextlib.contextmanager
def process(command, folder):
    log = folder / 'process.log'
    with log.open('wb') as stream:
        proc = subprocess.Popen(command, cwd=folder, stdin=subprocess.DEVNULL, stdout=stream, stderr=stream,
                                env={'PATH': '/usr/bin:/bin:/usr/sbin'}, start_new_session=True)
    try:
        yield proc
    except Exception:
        for path in (log, folder / 'error.log'):
            if path.exists():
                print(path.read_text(errors='replace')[-1600:])
        raise
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)


def fpm(stack, folder, side):
    sock = folder / 'f.sock'
    config = folder / 'fpm.conf'
    config.write_text(f'''[global]
error_log = {folder}/error.log
[book]
listen = {sock}
pm = {side}
pm.max_children = 8
pm.process_idle_timeout = 2s
''')
    command = [FPM, '-F', '-y', config, '-d', 'opcache.enable=1', '-d', 'opcache.jit=disable',
               '-d', 'opcache.file_update_protection=0', '-d', 'display_errors=0']
    proc = stack.enter_context(process(command, folder))
    for _ in range(500):
        crud.check(proc.poll() is None, f'{side} exited')
        if sock.is_socket():
            return proc.pid, f'SetHandler "proxy:unix:{sock}|fcgi://localhost/"'
        time.sleep(.01)
    raise RuntimeError(f'{side} failed to start')


def site(stack, root, side, binary, port):
    folder = root / side
    public = folder / 'public'
    ext = 'bhb' if side == 'BHB' else 'php'
    shutil.copytree(crud.APP / ext, public)
    crud.seed(folder / 'data', 10000)
    (public / 'hello').mkdir()
    (public / 'hello' / f'index.{ext}').write_text("<?php echo 'hello';")
    if side in ('static', 'ondemand'):
        crud.cache_probe(public)
        pid, handler = fpm(stack, folder, side)
        action = ''
    else:
        pid = None
        launcher = folder / 'run'
        if side == 'BHB':
            launcher.write_text(f'#!{binary} cgi\n')
            launcher.chmod(0o700)
        else:
            launcher.symlink_to(PHP_CGI)
        handler = 'SetHandler book-script'
        action = f'''ScriptAlias /run "{launcher}"
Action book-script /run
SetEnv BHB_DATA "{folder}/data"
<Directory "{folder}">
    Options FollowSymLinks ExecCGI
    Require all granted
</Directory>'''
    host = f'''Listen 127.0.0.1:{port}
<VirtualHost 127.0.0.1:{port}>
DocumentRoot "{public}"
DirectoryIndex index.{ext}
{action}
<Directory "{public}">
    Options None
    Require all granted
    <FilesMatch "(?i)\\.{ext}$">
        {handler}
    </FilesMatch>
</Directory>
</VirtualHost>
'''
    return (port, pid, folder), host


def servers(stack, root, binary):
    config = root / 'httpd.conf'
    modules = ''.join(f'LoadModule {m}_module /usr/libexec/apache2/mod_{m}.so\n' for m in MODULES.split())
    hosts = ''
    result = {}
    ports = set()
    for side in SIDES:
        port = crud.free_port()
        while port in ports:
            port = crud.free_port()
        ports.add(port)
        result[side], host = site(stack, root, side, binary, port)
        hosts += host
    config.write_text(f'''ServerRoot "{root}"
{modules}
ServerName 127.0.0.1
PidFile "{root}/httpd.pid"
ErrorLog "{root}/error.log"
DefaultRuntimeDir "{root}"
DocumentRoot "{root}"
TimeOut 30
StartServers 10
MinSpareServers 8
MaxSpareServers 16
MaxRequestWorkers 24
<Directory />
    Require all denied
</Directory>
{hosts}''')
    proc = stack.enter_context(process([HTTPD, '-f', config, '-D', 'FOREGROUND'], root))
    for _ in range(500):
        crud.check(proc.poll() is None, 'Apache exited')
        try:
            if crud.fetch(result['BHB'][0], '/style.css')[0] == 200:
                break
        except OSError:
            pass
        time.sleep(.01)
    else:
        raise RuntimeError('Apache failed to start')
    for side, (port, pid, folder) in result.items():
        result[side] = port, pid or proc.pid, folder
        reply = crud.fetch(port, '/hello/')
        crud.check(reply == (200, None, b'hello'), f'{side} hello: {reply!r}')
    crud.verify(result, uncached=('BHB', 'php-cgi'))
    print('Hello, Bloodbook bodies, writes, redirects and integrity passed.', flush=True)
    return result


def memory(pid):
    return crud.memory(pid, exclude='httpd')


def conditions(args):
    print(platform.platform(), platform.machine(), 'Python', platform.python_version())
    for binary in (HTTPD, PHP_CGI, FPM):
        print(subprocess.check_output([binary, '-v'], text=True).splitlines()[0])
    print(subprocess.check_output([crud.HERE.parent / 'bin/blood', '--version'], text=True).strip(),
          'BHB', args.bhb)
    print('Apache prefork, loopback HTTP, ab without keepalive, 10,000 contacts per database.')
    print('PHP-FPM via Unix sockets, OPcache on, JIT off, static 8 or ondemand up to 8 (2s idle).')
    print('RSS sums include shared pages per process and exclude httpd. Sampling can miss short CGI processes.')
    print(f'{args.repeat} rotating rounds, scale {args.scale:g}. Mean throughput, median of round percentiles (ab).')


def measure(root, running, args):
    print('After 5 seconds quiet, idle RSS and first Bloodbook list request')
    time.sleep(5)
    for side, (port, pid, _) in running.items():
        idle = memory(pid)
        start = time.perf_counter()
        status, _, body = crud.fetch(port, '/')
        elapsed = (time.perf_counter() - start) * 1000
        crud.check(status == 200 and body, f'{side} first request failed')
        print(f'{side:9} {idle:7.1f} MiB {elapsed:8.2f} ms', flush=True)
    timed = {side: running[side] for side in SIDES[:3]}
    crud.measure(root, args, timed, {'hello': '/hello/'}, memory)


def stop(signum, frame):
    raise SystemExit(128 + signum)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bhb', type=Path, default=crud.HERE.parent / 'build/bhb')
    parser.add_argument('--verify', action='store_true')
    parser.add_argument('--scale', type=float, default=1, help='multiply request counts, minimum 64 for ab percentiles')
    parser.add_argument('--repeat', type=int, default=3)
    args = parser.parse_args()
    if args.repeat < 1 or not math.isfinite(args.scale) or args.scale <= 0:
        parser.error('repeat and scale must be positive and finite')
    if os.geteuid() == 0:
        parser.error('run as a regular user')
    signal.signal(signal.SIGTERM, stop)
    args.bhb = args.bhb.resolve()
    conditions(args)
    with tempfile.TemporaryDirectory(prefix='book-') as tmp, contextlib.ExitStack() as stack:
        root = Path(tmp).resolve()
        running = servers(stack, root, args.bhb)
        if not args.verify:
            measure(root, running, args)


if __name__ == '__main__':
    main()
