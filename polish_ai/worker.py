from PyQt6.QtCore import QThread, pyqtSignal


class AIWorker(QThread):
    """Runs one AI request in the background."""
    sig_done = pyqtSignal(int, bool, str)  # request number, success, result or error

    def __init__(self, request_id: int, call):
        super().__init__()
        self.request_id = request_id
        self._call = call

    def run(self):
        try:
            success, result = self._call()
        except Exception as e:
            success, result = False, f"Unexpected error: {str(e)[:150]}"
        self.sig_done.emit(self.request_id, success, result)
