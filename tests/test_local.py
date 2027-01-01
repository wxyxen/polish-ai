"""The AI on this PC, without a real engine or model."""
import hashlib
import http.server
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtWidgets import QApplication

from polish_ai import local_ai
from polish_ai.api_client import APIClient
from polish_ai.config import BUILT_IN, ConfigManager
from polish_ai.local_ai import LocalAI, engine_path, find_models
from polish_ai.ui.connection_form import PROVIDERS, ConnectionForm

app = QApplication.instance() or QApplication([])


class FakeProcess:
    def __init__(self):
        self.code = None

    def poll(self):
        return self.code

    def kill(self):
        self.code = 1

    def wait(self, _=None):
        return self.code


DATA = bytes(range(256)) * 20000


class FlakyServer(http.server.BaseHTTPRequestHandler):
    """Sends at most 2 MB, then drops the connection."""
    starts = []

    def do_GET(self):
        start = int((self.headers.get("Range") or "bytes=0-")[6:-1])
        self.starts.append(start)
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(DATA) - start))
        self.end_headers()
        self.wfile.write(DATA[start:start + 2_000_000])

    def log_message(self, *_):
        pass


class DownloadTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ai = LocalAI(tmp.name)
        FlakyServer.starts = []
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FlakyServer)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.values = mock.patch.multiple(
            local_ai, MODEL_URL=f"http://127.0.0.1:{server.server_port}/", MODEL_BYTES=len(DATA),
            MODEL_SHA256=hashlib.sha256(DATA).hexdigest())
        self.values.start()
        self.addCleanup(self.values.stop)
        wait = mock.patch.object(self.ai._cancel_download, "wait", return_value=False)
        wait.start()
        self.addCleanup(wait.stop)

    def test_continues_after_lost_connections(self):
        path = self.ai.download_model()
        with open(path, "rb") as f:
            self.assertEqual(f.read(), DATA)
        self.assertGreater(len(FlakyServer.starts), 2)
        self.assertEqual(FlakyServer.starts, sorted(set(FlakyServer.starts)))  # Nothing twice
        self.assertEqual(self.ai.downloaded_bytes(), 0)
        self.assertFalse(self.ai.downloading)

    def test_stop_keeps_what_is_there(self):
        def stop(text):
            self.ai.cancel_download()
        with self.assertRaises(local_ai.Stopped):
            self.ai.download_model(stop)
        kept = self.ai.downloaded_bytes()
        self.assertGreater(kept, 0)
        self.assertTrue(os.path.isfile(self.ai.download_model()))
        self.assertIn(kept, FlakyServer.starts)

    def test_damaged_file_is_deleted(self):
        with mock.patch.object(local_ai, "MODEL_SHA256", "0"), self.assertRaisesRegex(RuntimeError, "damaged"):
            self.ai.download_model()
        self.assertEqual(os.listdir(os.path.dirname(self.ai.model_path)), [])

    def test_full_disk_is_explained_before_downloading(self):
        with mock.patch.object(local_ai.shutil, "disk_usage", return_value=mock.Mock(free=10)), \
                self.assertRaisesRegex(RuntimeError, "Not enough disk space"):
            self.ai.download_model()
        self.assertEqual(FlakyServer.starts, [])

    def test_gives_up_without_internet(self):
        with mock.patch.object(local_ai, "MODEL_URL", "http://127.0.0.1:1/"), \
                self.assertRaisesRegex(RuntimeError, "internet"):
            self.ai.download_model()

    def test_button_downloads_then_tries_it(self):
        m = ConfigManager(self.ai.folder)
        m.config["api"]["base_url"] = BUILT_IN
        with mock.patch("polish_ai.ui.connection_form.find_models", return_value=[]), \
                mock.patch.object(ConnectionForm, "check_connection") as tried:
            form = ConnectionForm(m, self.ai)
            form.load()
            self.assertFalse(form._get_row.isHidden() or form.check.isEnabled())
            form._on_get_model()
            end = time.monotonic() + 10
            while not tried.called and time.monotonic() < end:
                app.processEvents()
                time.sleep(0.01)
            tried.assert_called_once()
            self.assertEqual(form.local_model.currentData(), self.ai.model_path)
            self.assertTrue(form._get_row.isHidden())


class LocalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.ai = LocalAI(self.dir)

    def put(self, *parts, size=300_000_000):
        path = os.path.join(self.dir, *parts)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.truncate(size) if size < 1000 else None
        return path

    def test_lists_models_but_not_their_helper_files(self):
        names = ("models/a/big.gguf", "models/mmproj-F16.gguf", "models/mtp-x.gguf", "models/tiny.gguf",
                 "models/m-00001-of-00002.gguf", "models/m-00002-of-00002.gguf")
        for name in names:
            self.put(name)
        sizes = {"big.gguf": 5e9, "tiny.gguf": 1e6}
        with mock.patch.object(local_ai.os.path, "getsize", lambda p: sizes.get(os.path.basename(p), 3e9)), \
                mock.patch.object(local_ai.os.path, "expanduser", lambda p: os.path.join(self.dir, "none")):
            found = [os.path.basename(p) for p in find_models(self.dir)]
        self.assertEqual(found, ["m-00001-of-00002.gguf", "big.gguf"])

    def test_stops_only_when_idle_long_enough(self):
        process = self.ai._process = FakeProcess()
        self.ai._last_used = time.monotonic()
        self.ai.stop_if_idle(60)
        self.assertIsNone(process.code)
        self.ai._begin()
        self.ai.stop_if_idle(0)  # Busy, so it must not be cut off
        self.assertIsNone(process.code)
        self.ai._end()
        self.ai.stop_if_idle(0)
        self.assertEqual(process.code, 1)
        self.assertFalse(self.ai.ready)

    def test_wrong_download_is_thrown_away(self):
        answer = mock.MagicMock(headers={"Content-Length": "4"})
        answer.__enter__.return_value = answer
        answer.iter_content.return_value = [b"evil"]
        with mock.patch.object(local_ai.requests, "get", return_value=answer):
            with self.assertRaises(ValueError):
                self.ai.install()
        self.assertFalse(self.ai.installed)
        self.assertEqual(os.listdir(os.path.join(self.dir, "engine")), [])

    def test_text_never_goes_online_when_built_in_is_chosen(self):
        client = APIClient(BUILT_IN, "online-key")
        client.local = self.ai
        with mock.patch("requests.Session.request", side_effect=AssertionError("went online")):
            ok, message = client.polish("hi", "openai/gpt-4o-mini", "p")
        self.assertFalse(ok)
        self.assertIn("Settings", message)

    def test_marked_text_comes_back_clean(self):
        client = APIClient("http://localhost:1")
        client.mark_text = True
        answer = mock.Mock(status_code=200)
        answer.json.return_value = {"choices": [{"message": {"content": '<text>\n"Hello."\n</text>'}}]}
        with mock.patch.object(client._session, "post", return_value=answer) as post:
            self.assertEqual(client.polish('  "helo"\n', "m", "p"), (True, '  "Hello."\n'))
        self.assertIn('<text>\n  "helo"\n\n</text>', post.call_args.kwargs["json"]["messages"][1]["content"])

    def test_connection_needs_engine_and_model(self):
        m = ConfigManager(self.dir)
        m.config["api"].update(base_url=BUILT_IN, api_key="online-key")
        self.assertFalse(m.has_connection())
        m.config["api"]["local_model"] = self.put("models", "x.gguf")
        self.assertFalse(m.has_connection())
        self.put(os.path.relpath(engine_path(self.dir), self.dir))
        self.assertTrue(m.has_connection())

    def test_form_keeps_online_key_and_model(self):
        m = ConfigManager(self.dir)
        m.config["api"].update(api_key="online-key", model="my/model")
        model = self.put("models", "x.gguf")
        with mock.patch("polish_ai.ui.connection_form.find_models", return_value=[model]):
            form = ConnectionForm(m, self.ai)
            form.load()
            index = next(i for i, p in enumerate(PROVIDERS) if p[1] == BUILT_IN)
            form.provider.setCurrentIndex(index)
            form._on_provider(index)
            form.flush()
            self.assertEqual(m.config["api"]["base_url"], BUILT_IN)
            self.assertEqual(m.config["api"]["local_model"], model)
            self.assertTrue(form.model.isHidden() and form.check.text().startswith("Set up"))
            form.load()
            self.assertEqual(form.provider.currentIndex(), index)
            form.provider.setCurrentIndex(0)
            form._on_provider(0)
            form.flush()
        self.assertEqual((m.config["api"]["api_key"], m.config["api"]["model"]), ("online-key", "my/model"))
        self.assertNotEqual(m.config["api"]["base_url"], BUILT_IN)


if __name__ == "__main__":
    unittest.main()
