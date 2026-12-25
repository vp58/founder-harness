"""A bounded DNC screen child stops when its caller dies."""
import os
import subprocess
import sys
import textwrap
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]


class OrphanTests(unittest.TestCase):
    def test_child_exits_when_parent_is_killed(self):
        # Parent starts a child in its own session with DNC_PARENT_PID, then is killed.
        child_code = textwrap.dedent(f"""
            import sys, time
            sys.path.insert(0, {str(HERE)!r})
            import product_contact_screen as d
            d._die_with_parent()
            time.sleep(60)
        """)
        parent_code = textwrap.dedent(f"""
            import os, subprocess, sys, time
            env = dict(os.environ, DNC_PARENT_PID=str(os.getpid()))
            p = subprocess.Popen([sys.executable, "-c", {child_code!r}], start_new_session=True, env=env)
            print(p.pid, flush=True)
            time.sleep(60)
        """)
        parent = subprocess.Popen([sys.executable, "-c", parent_code], stdout=subprocess.PIPE, text=True)
        child_pid = int(parent.stdout.readline())
        time.sleep(1)
        parent.kill()
        parent.wait()
        deadline = time.time() + 15
        alive = True
        while time.time() < deadline:
            try:
                os.kill(child_pid, 0)
                pid, _ = os.waitpid(child_pid, os.WNOHANG) if False else (0, 0)
            except ProcessLookupError:
                alive = False
                break
            time.sleep(0.5)
        self.assertFalse(alive, "orphaned screen child kept running")


if __name__ == "__main__":
    unittest.main()
