# ✨ Polish AI (Windows Desktop)

An instant, system-wide text polisher for Windows. Highlight text anywhere—in your browser, Microsoft Word, Slack, Discord, VS Code, or Notepad—and instantly polish your writing in-place with a single click or keyboard shortcut, featuring instant **Undo** support.

---

## 🌟 Key Features

- **Floating Selection Bubble (Grammarly-style):**
  - Highlight any text with your mouse, and a subtle, non-intrusive `✨ Polish` button appears right near your cursor.
  - Built with native Windows `WS_EX_NOACTIVATE` technology: clicking the bubble **never** steals focus or loses your text selection.
- **Global Keyboard Shortcut & Smart Prompt Bar:**
  - **With text selected:** Press **`Ctrl + Alt + P`** to polish the selection instantly in-place.
  - **Without text selected:** Press **`Ctrl + Alt + P`** to open the sleek **Glassy AI Prompt Bar** (*"What should AI write for you?..."*). Type any request, press `Enter`, and AI drafts the text directly into your active window!
- **Instant Undo:**
  - Made a mistake or prefer the original draft?
  - Press **`Ctrl + Alt + Z`** or click **`⎌ Undo`** on the subtle floating toast to instantly revert to your original text.
  - Includes a **`📋 Copy Original`** button to quickly copy the unpolished draft to your clipboard.
- **System Tray Icon:**
  - Sits quietly in the Windows Taskbar Notification Area with quick controls (Polish, Undo, Toggle Bubble, Settings, and Quit).
- **OpenAI-Compatible BYOK (Bring Your Own Key):**
  - Works with **OpenRouter** (default), **OpenAI**, **Groq**, **Local Ollama**, or any custom OpenAI-compatible endpoint.
  - **Dynamic Model Picker:** Click `Test Connection & Fetch Models` to automatically query the `/models` endpoint and populate the dropdown.
  - **Model Name Override:** Type any model identifier (e.g., `anthropic/claude-3.5-sonnet`, `meta-llama/llama-3.3-70b-instruct`, `google/gemini-2.0-flash-001`, `gpt-4o-mini`) to override the picker.
- **Tone Presets & Prompt Studio:**
  - Switch between tone styles:
    - *Clean & Natural (Default)*
    - *Professional & Executive*
    - *Casual & Friendly*
    - *Concise & Direct*
    - *Fix Grammar & Typos Only*
  - Fully editable **System Prompt** with custom instructions and formatting rules.
- **Interactive Test Sandbox:**
  - Test your API key, model, and prompt directly inside the Settings dialog before using it system-wide.
- **Windows Startup Integration:**
  - Optional one-click toggle to automatically launch in the system tray when Windows starts.

---

## 🚀 Quick Start

### 1. Requirements
- Windows 10 or 11
- Python 3.10+ (Python 3.11 recommended)

### 2. Launch the Application
Simply double-click:
```bat
run.bat
```
*(Or for debugging with a live console window, double-click `run_debug.bat`)*

Alternatively, run from PowerShell / Terminal:
```powershell
python main.py
```

---

## ⚙️ Configuration & First Run

1. When you first launch the app (or if no API key is saved), the **Settings Window** will open automatically.
2. Enter your **API Key** (e.g. from [OpenRouter](https://openrouter.ai/keys) or [OpenAI](https://platform.openai.com/api-keys)).
3. Click **`🔄 Test Connection & Fetch Models`** to verify your connection and populate the latest available models.
4. Select your preferred model from the dropdown (or type an override in the **Model Name Override** box).
5. Click **`Save & Apply`**. The app is now minimized to your System Tray and ready for action!

---

## ⌨️ Default Shortcuts & Controls

| Action | Trigger | Description |
| :--- | :--- | :--- |
| **Polish Selection** | `Ctrl + Alt + P` (with selection) | Copies selected text, polishes via AI, and replaces it in-place. |
| **Glassy Prompt Bar** | `Ctrl + Alt + P` (no selection) | Pops up glassy prompt bar to draft/write text from scratch. |
| **Floating Bubble** | Mouse highlight | Appears ~25px above cursor upon text selection. Click to polish. |
| **Undo Last Polish** | `Ctrl + Alt + Z` | Reverts the last replacement back to original text. |
| **Dismiss Bubble** | `Escape` or Click | Hides the floating bubble or toast. |
| **Open Settings** | Tray Icon (Left-click) | Opens the Settings window. |
| **Context Menu** | Tray Icon (Right-click)| Opens the tray menu with quick toggles and actions. |

---

## 📁 File Structure

```
Polish-ai/
├── main.py                     # Application entry point with single-instance guard
├── run.bat                     # Silent Windows background launcher
├── run_debug.bat               # Console debug launcher
├── requirements.txt            # Python dependencies
├── polish_ai/
│   ├── config.py               # Settings manager, tone presets, autostart registry
│   ├── api_client.py           # OpenAI-compatible API client & model fetcher
│   ├── text_manager.py         # In-place clipboard capture, paste & undo stack
│   ├── global_hotkey.py        # Global keyboard shortcuts listener
│   ├── mouse_hook.py           # Selection detection listener for floating bubble
│   ├── ui/
│   │   ├── theme.py            # Windows 11 Fluent dark theme styling
│   │   ├── floating_bubble.py  # Non-activating floating "✨ Polish" widget
│   │   ├── undo_toast.py       # Non-activating floating "Undo" notification banner
│   │   ├── tray_icon.py        # System tray icon & context menu
│   │   └── settings_window.py  # Full settings dialog (BYOK, prompts, shortcuts, sandbox)
│   └── app.py                  # Core orchestrator tying everything together
```

---

## 🔒 Privacy & BYOK
- **No intermediary servers:** Your requests travel directly from your computer to the OpenAI-compatible endpoint you specify (e.g., OpenRouter or OpenAI).
- **Local Configuration:** Your API keys and preferences are stored locally on your machine at `%APPDATA%\PolishAI\config.json`.

