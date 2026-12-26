import os
import subprocess
import time
import urllib.request

from support import ROOT


def ready(data, port, previous_pid=None):
    end = time.monotonic() + 18
    while time.monotonic() < end:
        try:
            pid = int((data / "server.pid").read_text())
            if pid != previous_pid:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/setup", timeout=1) as result:
                    if result.status == 200:
                        return pid
        except (OSError, ValueError):
            pass
        time.sleep(0.2)
    raise RuntimeError("watchdog timeout")


if __name__ == "__main__":
    port = 8773
    data = ROOT / f".test-{port}-{int(time.time())}"
    env = dict(os.environ, DISPLAY_DATA=str(data))
    process = subprocess.Popen(
        ["powershell", "-NoProfile", "-File", "watch.ps1", "-Port", str(port)], cwd=ROOT, env=env
    )
    try:
        pid = ready(data, port)
        started = time.monotonic()
        os.kill(pid, 9)
        new = ready(data, port, pid)
        print("Server restart", round(time.monotonic() - started, 2), "s", pid, "->", new)
    finally:
        subprocess.run(["powershell", "-NoProfile", "-File", "stop.ps1"], cwd=ROOT, env=env, check=True)
        assert process.wait(10) == 0
