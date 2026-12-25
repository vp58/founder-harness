"""Read only Claude Code's built-in /usage, never credentials or model output."""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs
import fcntl
import os
import pty
import re
import select
import struct
import subprocess
import termios
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

ET = ZoneInfo(_owner_settings.time_zone())


def reset_time(value, now, days):
    m = re.match(r'(?:(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)(\d{1,2})(?:,|at)?)?(\d{1,2})(?::(\d\d))?(am|pm)', value, re.I)
    if not m:
        return None
    month, day, hour, minute, half = m.groups()
    if not 1 <= int(hour) <= 12:
        return None
    dt = now.replace(hour=int(hour)%12 + 12*(half.lower() == 'pm'), minute=int(minute or 0),
                     second=0, microsecond=0)
    if month:
        num = datetime.strptime(month, '%b').month
        dt = dt.replace(year=now.year + (num < now.month), month=num, day=int(day))
    elif dt <= now:
        dt += timedelta(days=1)
    if now < dt <= now + timedelta(days=days):
        return int(dt.timestamp())


def parse(data, now):
    text = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07','',data.decode(errors='ignore'))
    text = re.sub(r'\s+', '', text).lower()
    # Claude repaints by terminal cell, omitting unchanged characters.
    # Only normalize known all-model labels; model-specific pools stay separate.
    text = re.sub(r'currentweek\(a?l{1,2}models\)', 'currentweek(allmodels)', text)
    rows = []
    for label, minutes in [('currentsession',300),('currentweek(allmodels)',10080)]:
        block = text.rpartition(label)[2] if label in text else ''
        block = re.split(r'currentweek|extrausage|usagecredits',block)[0][:220]
        used = re.search(r'(?<![\d.])(\d{1,3})%used',block)
        if used and int(used[1]) <= 100:
            value = re.sub(r'^(?:resets|esets|sets|ets)', '', block[used.end():])
            reset = reset_time(value, now, 1 if minutes == 300 else 8)
            rows.append(dict(used_percent=int(used[1]),window_minutes=minutes,resets_at=reset))
    return rows


def read(exe, env, cwd):
    m, s = pty.openpty()
    p = None
    try:
        fcntl.ioctl(s,termios.TIOCSWINSZ,struct.pack("HHHH",55,150,0,0))
        cmd = [exe,'--safe-mode','--permission-mode','default','--strict-mcp-config','--setting-sources','','--tools','',
               '--settings','{"disableAllHooks":true}','/usage']
        p = subprocess.Popen(cmd,stdin=s,stdout=s,stderr=s,cwd=cwd,start_new_session=True,
                             env=dict(env, TERM='xterm-256color',TZ=_owner_settings.time_zone()))
        data = b''
        resized = False
        end = time.monotonic()+12
        while time.monotonic()<end and p.poll() is None and len(data)<131072:
            if select.select([m],[],[],.25)[0]:
                data += os.read(m,32768)
            elif len(parse(data,datetime.now(ET)))==2:
                break
        return parse(data,datetime.now(ET))
    finally:
        os.close(s)
        os.close(m)
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=2)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
