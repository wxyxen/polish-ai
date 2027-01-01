"""Runs an AI model on this PC, with no other app.

The engine is llama.cpp's llama-server: a separate hidden program that we start when it is
needed and stop when it isn't. It only listens on this PC and needs a password made up at each start.
"""
import glob
import hashlib
import os
import secrets
import shutil
import socket
import subprocess
import threading
import time
import zipfile
from typing import Callable, List, Optional, Tuple

import requests

from polish_ai.api_client import APIClient
from polish_ai.config import DEFAULT_GENERATION_PROMPT

# One version that was tested with Polish AI. To change it, update all three and run tests.local_check.
ENGINE_VERSION = "b13880"
ENGINE_URL = ("https://github.com/ggml-org/llama.cpp/releases/download/"
              f"{ENGINE_VERSION}/llama-{ENGINE_VERSION}-bin-win-vulkan-x64.zip")
ENGINE_SHA256 = "7cdfd16bd222b31295d97ef27154d55a0604b097fa6231e773dd00152900b95a"
ENGINE_MB = 31

# The model offered as a download. The address names one exact version, so the check below always fits.
MODEL_NAME = "Gemma 4 E4B"
MODEL_FILE = "gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf"
MODEL_URL = ("https://huggingface.co/unsloth/gemma-4-E4B-it-qat-GGUF/resolve/"
             f"8c5a9e4fd5482e2be20fe0bf013b4c262a8f4265/{MODEL_FILE}")
MODEL_SHA256 = "df0fd4ee07072c607c29a0a1cb4f98918426cca12f45a2776bdd6ee6d09a4de3"
MODEL_BYTES = 4215695776
SPARE_BYTES = 1_000_000_000  # Never fill the disk completely
TRIES = 6  # In a row without getting anything new

CONTEXT = 16384  # How much text fits, question and answer together
START_SECONDS = 180  # The first start on a PC prepares the graphics card, which is slow
RECOMMENDED = "gemma-4-e4b"  # Best of the small ones we compared, above all in Turkish
NOT_MODELS = ("mmproj", "mtp-", "imatrix", "ggml-vocab")  # Helper files that end in .gguf too


class Stopped(Exception):
    """We stopped it ourselves."""


def engine_path(folder: str) -> str:
    return os.path.join(folder, "engine", ENGINE_VERSION, "llama-server.exe")


def find_models(folder: str) -> List[str]:
    """Model files in our own folder and in LM Studio's. Smallest first."""
    found = {}
    for place in (os.path.join(folder, "models"), os.path.expanduser(r"~\.lmstudio\models")):
        for path in glob.glob(os.path.join(glob.escape(place), "**", "*.gguf"), recursive=True):
            name = os.path.basename(path).lower()
            split = "-of-0" in name and "-00001-of-" not in name  # Later parts of one big model
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            if size > 200e6 and not split and not name.startswith(NOT_MODELS):
                found[os.path.normpath(path)] = size
    return sorted(found, key=found.get)


def model_label(path: str) -> str:
    name = os.path.splitext(os.path.basename(path))[0]
    try:
        return f"{name} ({os.path.getsize(path) / 1e9:.1f} GB)"
    except OSError:
        return f"{name} (file not found)"


class LocalAI:
    def __init__(self, folder: str):
        self.folder = folder
        self._start_lock = threading.Lock()  # One start at a time
        self._install_lock = threading.Lock()
        self._state = threading.Lock()       # Guards the fields below; only ever held for a moment
        self._process: Optional[subprocess.Popen] = None
        self._model = ""
        self._ready = False
        self._busy = 0
        self._last_used = 0.0
        self._port = 0
        self._password = ""
        self._job = None
        self._download_lock = threading.Lock()
        self._cancel_download = threading.Event()

    # --- Engine files ---

    @property
    def installed(self) -> bool:
        return os.path.isfile(engine_path(self.folder))

    def install(self, progress: Callable[[int], None] = lambda percent: None):
        """Downloads the engine, and only keeps it if it is exactly the file that was tested."""
        with self._install_lock:
            if self.installed:
                return
            home = os.path.join(self.folder, "engine")
            new = os.path.join(home, ENGINE_VERSION + ".new")
            archive = os.path.join(home, "download.zip")
            shutil.rmtree(new, ignore_errors=True)
            os.makedirs(new)
            try:
                digest, done = hashlib.sha256(), 0
                with requests.get(ENGINE_URL, stream=True, timeout=(10, 30)) as answer, open(archive, "wb") as f:
                    answer.raise_for_status()
                    total = int(answer.headers.get("Content-Length") or ENGINE_MB * 1e6)
                    for chunk in answer.iter_content(1 << 18):
                        f.write(chunk)
                        digest.update(chunk)
                        done += len(chunk)
                        progress(min(100, done * 100 // total))
                if digest.hexdigest() != ENGINE_SHA256:
                    raise ValueError("the downloaded file is not the expected one")
                with zipfile.ZipFile(archive) as z:
                    for item in z.infolist():
                        name = os.path.basename(item.filename)
                        if name in ("llama-server.exe", "llama-server-impl.dll") or name.startswith("LICENSE") or (
                                name.endswith(".dll") and not name.endswith("-impl.dll")):
                            with z.open(item) as source, open(os.path.join(new, name), "wb") as target:
                                shutil.copyfileobj(source, target)
                os.replace(new, os.path.dirname(engine_path(self.folder)))
            finally:
                shutil.rmtree(new, ignore_errors=True)
                if os.path.exists(archive):
                    os.remove(archive)

    # --- Model download ---

    @property
    def model_path(self) -> str:
        return os.path.join(self.folder, "models", MODEL_FILE)

    @property
    def downloading(self) -> bool:
        return self._download_lock.locked()

    def downloaded_bytes(self) -> int:
        """What is left of a download that was stopped, so it can continue."""
        try:
            return os.path.getsize(self.model_path + ".part")
        except OSError:
            return 0

    def cancel_download(self):
        self._cancel_download.set()

    def download_model(self, progress: Callable[[str], None] = lambda text: None) -> str:
        """Returns the model's path. Continues where it stopped, also after a lost connection."""
        if not self._download_lock.acquire(blocking=False):
            raise RuntimeError("The model is already being downloaded.")
        try:
            self._cancel_download.clear()
            if not os.path.isfile(self.model_path):
                self._fetch_model(progress)
            return self.model_path
        finally:
            self._download_lock.release()

    def _fetch_model(self, progress):
        part = self.model_path + ".part"
        os.makedirs(os.path.dirname(part), exist_ok=True)
        need = MODEL_BYTES - self.downloaded_bytes() + SPARE_BYTES
        free = shutil.disk_usage(os.path.dirname(part)).free
        if free < need:
            raise RuntimeError(f"Not enough disk space: {need / 1e9:.1f} GB is needed and {free / 1e9:.1f} GB is free.")
        failures = 0
        while self.downloaded_bytes() < MODEL_BYTES:
            before = self.downloaded_bytes()
            try:
                self._fetch_rest(part, before, progress)
            except requests.RequestException as e:
                status = e.response.status_code if e.response is not None else 0
                failures = 1 if self.downloaded_bytes() > before else failures + 1
                if failures >= TRIES or 400 <= status < 500 and status != 429:
                    raise RuntimeError("The download stopped. Check your internet connection, then continue.") from e
                progress("Connection lost. Trying again.")
                if self._cancel_download.wait(2 ** failures):
                    raise Stopped() from e
        progress("Checking the file.")
        digest = hashlib.sha256()
        with open(part, "rb") as f:
            while chunk := f.read(1 << 22):
                digest.update(chunk)
                if self._cancel_download.is_set():
                    raise Stopped()
        if digest.hexdigest() != MODEL_SHA256:
            os.remove(part)
            raise RuntimeError("The downloaded file was damaged, so it was deleted. Please try again.")
        os.replace(part, self.model_path)

    def _fetch_rest(self, part: str, start: int, progress):
        headers = {"Range": f"bytes={start}-"} if start else {}
        with requests.get(MODEL_URL, headers=headers, stream=True, timeout=(10, 30)) as answer:
            answer.raise_for_status()
            if answer.status_code != 206:
                start = 0  # It sends the whole file again
            shown = -1
            with open(part, "ab" if start else "wb") as f:
                for chunk in answer.iter_content(1 << 20):
                    if self._cancel_download.is_set():
                        raise Stopped()
                    f.write(chunk)
                    start += len(chunk)
                    if start * 100 // MODEL_BYTES != shown:
                        shown = start * 100 // MODEL_BYTES
                        progress(f"Downloading: {shown}% ({start / 1e9:.1f} of {MODEL_BYTES / 1e9:.1f} GB)")
        if start < MODEL_BYTES:
            raise requests.ConnectionError("The connection closed early")

    # --- Starting and stopping ---

    @property
    def ready(self) -> bool:
        return self._ready and self._alive()

    def _alive(self) -> bool:
        process = self._process
        return process is not None and process.poll() is None

    def _ensure(self, model: str):
        """Returns once the model is loaded. Call it from a background thread."""
        with self._start_lock:
            if self.ready and self._model == model:
                return
            self.stop()
            if not os.path.isfile(model):
                raise RuntimeError("The model file was not found. Choose another in Settings.")
            # If it can't start with the graphics card, the processor is slower but nearly always works
            if not self._launch(model, []) and not self._launch(model, ["--device", "none"]):
                raise RuntimeError("This model could not start. It may be too big for this PC, or too new or damaged.")

    def _launch(self, model: str, extra: List[str]) -> bool:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        password = secrets.token_hex(16)
        exe = engine_path(self.folder)
        env = {k: v for k, v in os.environ.items() if not k.startswith("LLAMA_")}
        env["LLAMA_API_KEY"] = password  # Not on the command line, where other programs could see it
        process = subprocess.Popen(
            [exe, "-m", model, "--host", "127.0.0.1", "--port", str(port), "-c", str(CONTEXT), "--parallel", "1",
             "--reasoning", "off", "--no-ui", "--offline", *extra],
            cwd=os.path.dirname(exe), env=env, creationflags=subprocess.CREATE_NO_WINDOW,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._tie_to_us(process)
        with self._state:
            self._process, self._model, self._port, self._password = process, model, port, password
        deadline = time.monotonic() + START_SECONDS
        while time.monotonic() < deadline:
            if self._process is not process:
                raise Stopped()
            if process.poll() is not None:
                return False
            try:
                if requests.get(f"http://127.0.0.1:{port}/health", timeout=2).status_code == 200:
                    with self._state:
                        if self._process is process:
                            self._ready = True
                            return True
            except requests.RequestException:
                pass
            time.sleep(0.1)
        self.stop()
        return False

    def _tie_to_us(self, process):
        """Windows closes the engine when Polish AI ends, even after a crash."""
        try:
            import win32job
            if self._job is None:
                self._job = win32job.CreateJobObject(None, "")
                kind = win32job.JobObjectExtendedLimitInformation
                info = win32job.QueryInformationJobObject(self._job, kind)
                info["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                win32job.SetInformationJobObject(self._job, kind, info)
            win32job.AssignProcessToJobObject(self._job, int(process._handle))
        except Exception as e:
            print(f"The AI engine could not be tied to Polish AI: {e}")

    def stop(self):
        """Frees the memory right away. Whatever it was working on is dropped."""
        with self._state:
            self._stop_now()

    def _stop_now(self):
        process, self._process, self._ready = self._process, None, False
        if process is not None:
            process.kill()
            try:
                process.wait(5)
            except subprocess.TimeoutExpired:
                pass

    def stop_if_idle(self, seconds: float):
        with self._state:
            if self._process is not None and not self._busy and time.monotonic() - self._last_used >= seconds:
                self._stop_now()

    # --- Using it ---

    def _begin(self):
        with self._state:
            self._busy += 1

    def _end(self):
        with self._state:
            self._busy -= 1
            self._last_used = time.monotonic()

    def prepare(self, model: str):
        """Loads the model ahead of time. Does nothing if that isn't possible."""
        if self.ready and self._model == model:
            with self._state:
                self._last_used = time.monotonic()
            return
        threading.Thread(target=self._prepare, args=(model,), daemon=True).start()

    def _prepare(self, model: str):
        self._begin()
        try:
            if self.installed:
                self._ensure(model)
        except Exception as e:
            print(f"The AI could not get ready early: {e}")  # The real request explains it to the user
        finally:
            self._end()

    def polish(self, text: str, model: str, prompt: str, temperature: float, max_tokens: int) -> Tuple[bool, str]:
        if not self.installed or not model:
            return False, "The AI on this PC is not set up yet. Open Settings to finish."
        self._begin()
        try:
            self._ensure(model)
            process = self._process
            client = APIClient(f"http://127.0.0.1:{self._port}/v1", self._password)
            client.mark_text = prompt != DEFAULT_GENERATION_PROMPT  # There the text is the request
            client.read_seconds = 180.0  # Slower PCs need longer
            ok, result = client.polish(text, "local", prompt, temperature, max_tokens)
            if not ok and (process is None or process.poll() is not None):
                return False, "The AI on this PC stopped. Your text was not changed."
            if not ok and "context" in result.lower():
                return False, "This text is too long for the AI on this PC. Try a shorter piece."
            return ok, result
        except Stopped:
            return False, "The AI on this PC was stopped. Your text was not changed."
        except (OSError, RuntimeError) as e:
            return False, str(e)
        finally:
            self._end()
