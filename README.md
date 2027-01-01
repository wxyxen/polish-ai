# Polish AI

Improve text anywhere in Windows. Highlight it, click the pen, and it is replaced with a better version.

## Start

You need Windows 10 or 11 and Python 3.10 or newer.

1. Once only, in this folder:
   ```powershell
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   ```
2. Double-click `run.bat`. The app sits by the clock. The first time, it helps you connect an AI service.

`run_debug.bat` does the same but shows error messages in a window.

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

**The window**
- **History:** the last 30 days. Search, compare, copy, delete, or turn saving off.
- **Actions:** edit, add, reorder or hide actions, and give them shortcuts.
- **Settings:** shortcuts, AI connection, and apps where Polish AI is off or starts with another action.

## AI on this PC

Free, private, and no other AI app needed. In Settings > AI connection, choose **On this PC**.

1. Pick a model. Models from LM Studio are found by themselves; or download a `.gguf` file, such as [Gemma 4 E4B](https://huggingface.co/unsloth/gemma-4-E4B-it-qat-GGUF) (4.2 GB), and choose it.
2. Click **Set up**. This downloads the engine ([llama.cpp](https://github.com/ggml-org/llama.cpp), 31 MB) and tries the model. The first time can take a minute.

The model loads when the pen appears and leaves memory 2 minutes after use. Both can be changed.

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
