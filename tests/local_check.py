"""Really downloads the engine and runs a model.  Run: python -m tests.local_check MODEL.gguf [FOLDER]
Nothing appears on screen. FOLDER keeps the engine between runs."""
import os
import subprocess
import sys
import tempfile
import threading
import time

from polish_ai.config import DEFAULT_SYSTEM_PROMPT
from polish_ai.local_ai import LocalAI

if len(sys.argv) > 3:  # Used below: start the engine, then vanish without cleaning up
    ai = LocalAI(sys.argv[2])
    ai._ensure(sys.argv[1])
    print(ai._process.pid, flush=True)
    os._exit(1)

model = os.path.normpath(sys.argv[1])
home = tempfile.TemporaryDirectory() if len(sys.argv) < 3 else None
folder = sys.argv[2] if home is None else home.name
ai, failed = LocalAI(folder), []


def check(name, ok, note=""):
    print("ok  " if ok else "FAIL", name, note)
    if not ok:
        failed.append(name)


def running(pid):
    return str(pid) in subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout


def polish(text="this sentense have two mistake."):
    start = time.monotonic()
    ok, answer = ai.polish(text, model, DEFAULT_SYSTEM_PROMPT, 0.3, 4096)
    return ok, answer, f"{time.monotonic() - start:.1f}s {answer[:70]!r}"


ai.install()
check("engine installed", ai.installed)
ok, _, note = polish()
check("first answer", ok, note)
ok, _, note = polish()
check("second answer", ok, note)
long_text = "\n\n".join(f"{i}. she dont like the plan becuase it cost to much money and take to long time." for i in range(1, 81))
ok, answer, note = polish(long_text)
check("long text stays complete", ok and "80." in answer and "1." in answer, note[:5])
ok, answer, _ = polish("word " * 30000)
check("too long is explained", not ok and "too long" in answer, answer[:60])
pid = ai._process.pid
ai.stop_if_idle(0)
time.sleep(0.5)
check("stops when idle", not running(pid))

result = []
thread = threading.Thread(target=lambda: result.append(polish("Write about the sea. " * 300)))
thread.start()
time.sleep(0.7)
start = time.monotonic()
ai.stop()
thread.join(10)
check("cancel while starting", bool(result) and not result[0][0], f"{time.monotonic() - start:.1f}s")
ok, _, note = polish()
check("works again after cancel", ok, note)

ai._process.kill()
time.sleep(0.5)
ok, _, note = polish()
check("recovers after the engine crashes", ok, note)
import requests
code = requests.post(f"http://127.0.0.1:{ai._port}/v1/chat/completions", json={"messages": []}, timeout=5).status_code
check("other programs need the password", code == 401, str(code))
ai.stop()

bad = os.path.join(folder, "bad.gguf")
with open(bad, "wb") as f:
    f.write(b"not a model")
ok, answer = ai.polish("hi", bad, "p", 0.3, 50)
os.remove(bad)
check("broken model is explained", not ok and "could not start" in answer, answer)

child = subprocess.run([sys.executable, "-m", "tests.local_check", model, folder, "crash"], capture_output=True, text=True)
time.sleep(1)
check("engine closes if Polish AI crashes", child.stdout.strip().isdigit() and not running(int(child.stdout)), child.stderr[-200:])
if home:
    home.cleanup()
print("FAILED: " + ", ".join(failed) if failed else "All passed")
sys.exit(bool(failed))
