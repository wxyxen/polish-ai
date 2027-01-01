"""Makes dist/PolishAI-Setup-VERSION.exe.

Needs:  python -m pip install pyinstaller   and Inno Setup 6 (give the path of ISCC.exe).
Run:    python installer/build.py "C:\\path\\to\\ISCC.exe"
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtGui import QGuiApplication

from polish_ai import __version__
from polish_ai.ui.icons import app_icon

app = QGuiApplication([])
os.makedirs("build", exist_ok=True)
if not app_icon().pixmap(256, 256).save("build/app.ico"):
    sys.exit("The icon could not be made")
subprocess.run([sys.executable, "-m", "PyInstaller", "main.py", "--name", "PolishAI", "--noconfirm", "--clean",
                "--windowed", "--log-level", "WARN", "--icon", os.path.abspath("build/app.ico"),
                "--specpath", "build", "--add-data", os.path.abspath("polish_ai/ui/assets") + ";polish_ai/ui/assets",
                "--hidden-import", "win32job"], check=True)
subprocess.run([sys.argv[1], "/Q", f"/DVersion={__version__}", "installer/setup.iss"], check=True)
print("Made", os.path.join("dist", f"PolishAI-Setup-{__version__}.exe"))
