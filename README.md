# Polish AI

Improve text anywhere in Windows. Highlight it, click the pen, and it is replaced with a better version.

![Highlight text, click the pen, and it is replaced](docs/polish.png)

## Start

You need Windows 10 or 11 (64-bit).

1. Download **PolishAI-Setup** from [Releases](https://github.com/wxyxen/polish-ai/releases/latest) and run it. No administrator password is needed.
2. Windows may say "Windows protected your PC", because the installer is not signed with a paid certificate. If you downloaded it from the page above, choose **More info > Run anyway**.
3. Choose an AI: an online service with your own key, or [one that runs on your PC](#ai-on-this-pc).

The app then sits by the clock.

## Use

| Do this | What happens |
| :--- | :--- |
| Highlight text and click the pen | Your first action (normally Polish) runs |
| Hover over the pen | More actions |
| Select text, press `Ctrl+Alt+P` | Command bar: Enter polishes, or type a command such as "translate to English" |
| Press `Ctrl+Alt+P` with nothing selected | Describe a text and it is written for you |
| `Ctrl+Alt+Z` | Undo the last change |
| `Esc` | Cancel or close |
| Click the icon by the clock | Open the window |
| Right-click the icon | Pause for 1 hour, copy the last original text, quit |

![The command bar](docs/command-bar.png)

**The window**
- **History:** the last 30 days. Search, compare, copy, delete, or turn saving off.
- **Actions:** edit, add, reorder or hide actions, and give them shortcuts.
- **Settings:** shortcuts, AI connection, and apps where Polish AI is off or starts with another action.

## AI on this PC

Free, private, and no other AI app needed. In Settings > AI connection, choose **On this PC**.

1. Click **Download Gemma 4 E4B** (4.2 GB). You can stop and continue later. Models from LM Studio are found by themselves, and you can choose any other `.gguf` file.
2. If you picked a model yourself, click **Set up**. After a download this happens by itself. It downloads the engine ([llama.cpp](https://github.com/ggml-org/llama.cpp), 31 MB) and tries the model. The first time can take a minute.

The model loads when the pen appears and leaves memory 2 minutes after use. Both can be changed.

<img src="docs/on-this-pc.png" alt="The settings for AI on this PC" width="620">

## Good to know

- Text is pasted only if the same text is still selected in the same window. Otherwise you can copy the result.
- The pen only appears where you can type. For text you can only read, select it and press `Ctrl+Alt+P`, then use Changes > Copy.
- What you had copied is put back afterwards.
- Popups keep clear of the selected text. Drag them anywhere, also by their buttons.
- Terminals and password managers are skipped unless you change that in Settings.

## Privacy

- The text you choose goes straight to the AI service you picked. There is no server in between. With **On this PC**, it never leaves your PC.
- Everything is stored in `%APPDATA%\PolishAI`. The AI key is encrypted for your Windows account. **History is not encrypted.**

## For developers

Run it from the source with Python 3.10 or newer:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Then double-click `run.bat`, or `run_debug.bat` to see error messages. `installer/build.py` makes the installer. To release a version, change it in `polish_ai/__init__.py` and push a matching tag such as `v1.0.1`; GitHub builds and publishes it.

| Path | Purpose |
| :--- | :--- |
| `polish_ai/app.py` | Connects everything; one path for every request |
| `polish_ai/text_manager.py`, `winapi.py` | Reading, replacing and undoing text safely |
| `polish_ai/actions.py`, `config.py`, `history.py` | Actions, settings, history |
| `polish_ai/api_client.py`, `worker.py` | AI requests |
| `polish_ai/local_ai.py` | AI on this PC: engine download, start and stop |
| `polish_ai/global_hotkey.py`, `mouse_hook.py`, `text_field.py` | Shortcuts and highlight detection |
| `polish_ai/ui/` | Popup, command bar, window and design |

```powershell
.venv\Scripts\python -m unittest tests.test_core tests.test_editor tests.test_popups tests.test_cursor tests.test_text_field tests.test_local   # Quick, nothing on screen
.venv\Scripts\python -m tests.live_check                             # Real keys and mouse for about 45 s; don't touch the PC
.venv\Scripts\python -m tests.local_check model.gguf                # Real engine and model, nothing on screen
.venv\Scripts\python -m tests.gallery some-folder light              # Pictures of every screen
```

Set `POLISH_AI_HOME` to a folder to run with separate settings.

## Licence

[GNU General Public License v3.0](LICENSE). You may use, change and share Polish AI, but versions you share must stay under the same licence, with their source code.
