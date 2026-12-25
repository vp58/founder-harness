#!/usr/bin/env python3
"""Start cx-chat workers at full processor speed.

Workers started from a terminal server can inherit macOS's
throttled scheduling. A worker may receive too little
processor time even when the Mac has idle capacity, causing pre-send checks
to time out. A process cannot lift that limit on itself. A terminal server started
by a LaunchAgent with ProcessType Interactive is not throttled and keeps the
same iCloud file access, which a plain LaunchAgent job does not.

`serve` runs inside that server (LaunchAgent com.harness.cx-worker-spawner).
dispatch_headless.py calls spawn(), which hands over argv, folder, environment
and stdin on a private socket and gets the pid back. Nothing is written to disk.
If the helper is missing or slow, spawn() starts the worker the old way.

Enable the helper only after obtaining the required approval.
If listing protected folders stalls, check whether macOS has granted
the intended tmux executable access to those folders.
A Homebrew tmux upgrade can change the program's
identity, so macOS may ask again. Verify the executable and requested folder before granting access.

After a reboot, check which job starts the terminal server. A
LaunchAgent with no ProcessType can start a throttled server, and workers
under it can inherit that setting. Configure the launching job as Interactive too.

Turn off: launchctl bootout gui/$(id -u)/com.harness.cx-worker-spawner, then
tmux -L cx-workers kill-server, then move the plist out of ~/Library/LaunchAgents.
Running workers survive and new ones use the plain launch.

A request is never started twice: the helper kills what it started unless the
caller confirms it received the pid, and the caller hangs up before falling back.
"""
import json, os, signal, socket, struct, subprocess, sys, time

NICE = "5"  # below Owner's own apps, on every core


def sock_path():
    # 65537 is _CS_DARWIN_USER_TEMP_DIR: this login's private folder, the same in every session.
    return os.environ.get("CX_SPAWNER_SOCK") or os.path.join(
        os.confstr(65537), "cx-worker-spawner.sock")


def _read(conn, n):
    buf = b""
    while len(buf) < n:
        part = conn.recv(n - len(buf))
        if not part:
            raise ConnectionError("caller hung up")
        buf += part
    return buf


def _start(argv, cwd, env, stdin):
    return subprocess.Popen(argv, cwd=cwd, env=env, stdin=stdin, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True)


def spawn(argv, cwd, env, stdin, timeout=5):
    """Return (pid, "fast") through the helper, or (pid, "fallback") the old way."""
    try:
        with socket.socket(socket.AF_UNIX) as c:
            c.settimeout(timeout)
            c.connect(sock_path())
            body = json.dumps({"argv": argv, "cwd": cwd, "env": env}).encode()
            socket.send_fds(c, [struct.pack("!I", len(body))], [stdin.fileno()])
            c.sendall(body)
            pid = struct.unpack("!I", _read(c, 4))[0]
            if pid:
                c.sendall(b"k")
                return pid, "fast"
    except (OSError, ValueError):
        pass
    return _start(argv, cwd, env, stdin).pid, "fallback"


def _handle(conn, children):
    conn.settimeout(5)
    head, fds, _, _ = socket.recv_fds(conn, 4, 1)
    proc = None
    try:
        head += _read(conn, 4 - len(head))
        req = json.loads(_read(conn, struct.unpack("!I", head)[0]))
        proc = _start(["/usr/bin/nice", "-n", NICE] + req["argv"], req["cwd"], req["env"], fds[0])
        children.append(proc)
        conn.sendall(struct.pack("!I", proc.pid))
        _read(conn, 1)
    except Exception:
        if proc:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
        raise
    finally:
        for fd in fds:
            os.close(fd)


def serve():
    path = sock_path()
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    os.umask(0o077)
    children = []
    with socket.socket(socket.AF_UNIX) as s:
        s.bind(path)
        s.listen(16)
        s.settimeout(1)
        while True:
            children[:] = [p for p in children if p.poll() is None]
            try:
                conn, _ = s.accept()
            except socket.timeout:
                continue
            with conn:
                try:
                    _handle(conn, children)
                except Exception as e:
                    print(time.strftime("%F %T"), "refused:", type(e).__name__, flush=True)


if __name__ == "__main__":
    if sys.argv[1:] != ["serve"]:
        sys.exit("usage: worker_spawner.py serve")
    serve()
