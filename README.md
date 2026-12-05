# Jarvis V1

![Jarvis V1 standing by](docs/screenshot.png)

Jarvis V1 is a voice-interactive AI assistant that can communicate, learn, adapt, and grow with you. It can switch between an online AI brain and a fully local offline brain, providing flexibility, privacy, and independence from the cloud. The foundation of a smarter, evolving personal assistant.

## Features
- **Two brains, one click apart:** Claude (online, needs your Anthropic API key) or a local model through Ollama (offline, nothing leaves your PC).
- **Talk or type:** press **Mic** and speak, or type. Turn on **Hands-free** and just say "Jarvis…".
- **Spoken replies:** choose a voice and speaking speed in Settings.
- **Runs on your own computer:** the server listens on this PC only (127.0.0.1), and it needs nothing beyond Python itself.

## Download & install (Windows)
1. Install [Python 3](https://www.python.org/downloads/).
2. Download **Jarvis-…-Windows.zip** (under **Assets**) from the [latest release](https://github.com/Pnipper/Jarvis-V1/releases/latest), right-click it and choose **Extract All...**.
3. Double-click **Start Jarvis.bat**. Jarvis opens in your browser at http://127.0.0.1:8766 (use Chrome or Edge for voice).
   - Optional: double-click **Create Desktop Shortcut.bat** for a desktop shortcut with the JV-1 logo.
4. Open **Settings** and set up at least one brain:
   - **Online:** paste your Anthropic API key.
   - **Offline:** install [Ollama](https://ollama.com), pull a model (for example `ollama pull huihui_ai/qwen3-abliterated:8b`), and enter its name.

Jarvis uses port 8766 and Sound Deck uses 8765, so both can run at once. Your settings, including the API key, are saved in `config.json` next to `jarvis.py`. That file is never uploaded, so don't share it.

## License

MIT. See [LICENSE](LICENSE).
