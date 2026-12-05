#!/usr/bin/env python3
"""
J.A.R.V.I.S. - a personal assistant that runs on your own computer.

Two switchable brains:
  * "claude" -> Claude Sonnet 5.5 through the Anthropic API (needs your API key)
  * "local"  -> an open-source model running on this PC through Ollama

Only the Python standard library is used, so there is nothing to pip install.
The server listens on this computer only (127.0.0.1).
"""
import json
import os
import re
import sys
import threading
import urllib.error
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONFIG_PATH = BASE / "config.json"

DEFAULTS = {
    "anthropic_api_key": "",
    "anthropic_base_url": "https://api.anthropic.com",
    "claude_model": "claude-sonnet-5-5",
    "ollama_url": "http://127.0.0.1:11434",
    "local_model": "huihui_ai/qwen3-abliterated:8b",
    "local_ctx": 4096,
    "local_keep_alive": "30m",
    "local_think": False,
    "user_name": "",
    "port": 8766,  # 8765 belongs to Sound Deck
    "max_history": 24,
    "max_tokens": 1024,
}

EDITABLE = ("anthropic_api_key", "claude_model", "ollama_url", "local_model", "user_name")


class BrainError(Exception):
    """A problem talking to one of the brains, with a message safe to show the user."""


# ----------------------------------------------------------------- config
def read_file_cfg():
    if CONFIG_PATH.exists():
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def effective_cfg():
    cfg = dict(DEFAULTS)
    cfg.update(read_file_cfg())
    if int(cfg.get("port", 8766)) == 8765:  # older Jarvis shared Sound Deck's port
        cfg["port"] = 8766
    if not str(cfg.get("anthropic_api_key", "")).strip():
        cfg["anthropic_api_key"] = os.environ.get("ANTHROPIC_API_KEY", "")
    return cfg


def write_file_cfg(updates):
    data = read_file_cfg()
    data.update(updates)
    CONFIG_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


# ----------------------------------------------------------------- prompts
def system_prompt(cfg):
    name = str(cfg.get("user_name", "")).strip()
    addr = f" Address the user as {name}." if name else ""
    return (
        "You are JARVIS, a calm, quick-witted personal assistant running on the user's own computer. "
        "Your replies are often spoken aloud, so keep them short and natural, usually one to three sentences. "
        "Do not use markdown, bullet points or emojis unless the user asks for a list or for code. "
        "If you are unsure about something, say so plainly." + addr
    )


def clean_messages(raw, limit):
    """Keep only valid {role, content} pairs, merge repeats, and make sure the list starts with the user."""
    out = []
    for m in raw or []:
        if not isinstance(m, dict):
            continue
        role, content = m.get("role"), m.get("content")
        if role not in ("user", "assistant") or not isinstance(content, str) or not content.strip():
            continue
        if out and out[-1]["role"] == role:
            out[-1]["content"] += "\n" + content.strip()
        else:
            out.append({"role": role, "content": content.strip()})
    out = out[-int(limit):]
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out


# ----------------------------------------------------------------- http helpers
def http_json(url, payload=None, headers=None, timeout=300):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers or {}, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def error_detail(err):
    body = err.read().decode("utf-8", "replace")
    try:
        parsed = json.loads(body)
        if isinstance(parsed.get("error"), dict):
            return parsed["error"].get("message", body)
        return parsed.get("error", body)
    except Exception:
        return body[:300]


# ----------------------------------------------------------------- brains
def ask_claude(cfg, messages):
    key = str(cfg.get("anthropic_api_key", "")).strip()
    if not key:
        raise BrainError("No Anthropic API key yet. Open Settings and paste your key.")
    body = {
        "model": cfg["claude_model"],
        "max_tokens": int(cfg["max_tokens"]),
        "system": system_prompt(cfg),
        "messages": messages,
    }
    headers = {"content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"}
    try:
        data = http_json(cfg["anthropic_base_url"].rstrip("/") + "/v1/messages", body, headers)
    except urllib.error.HTTPError as e:
        raise BrainError(f"Claude API error ({e.code}): {error_detail(e)}")
    except urllib.error.URLError as e:
        raise BrainError(f"Could not reach the Claude API. Check your internet connection. ({e.reason})")
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()
    return text or "(Claude sent back an empty reply.)"


THINK_RE = re.compile(r"<think>.*?</think>", re.S)


def strip_thinking(text):
    """Qwen3-style models can print their private reasoning in <think> tags. Remove it."""
    text = THINK_RE.sub("", text)
    if "</think>" in text:
        text = text.split("</think>")[-1]
    return text.strip()


def ask_local(cfg, messages):
    model = cfg["local_model"]
    is_qwen3 = "qwen3" in model.lower()
    think = bool(cfg.get("local_think", False))
    sys_text = system_prompt(cfg) + (" /no_think" if (is_qwen3 and not think) else "")
    body = {
        "model": model,
        "messages": [{"role": "system", "content": sys_text}] + messages,
        "stream": False,
        "keep_alive": cfg.get("local_keep_alive", "30m"),
        "options": {"num_ctx": int(cfg.get("local_ctx", 4096))},
    }
    if is_qwen3:
        body["think"] = think
    url = cfg["ollama_url"].rstrip("/") + "/api/chat"
    data = None
    for attempt in range(2):
        try:
            data = http_json(url, body, {"content-type": "application/json"}, timeout=900)
            break
        except urllib.error.HTTPError as e:
            detail = str(error_detail(e))
            if e.code == 404:
                raise BrainError(f"The local model '{model}' is not installed yet. Open Command Prompt and run:  ollama pull {model}")
            if attempt == 0 and "think" in body and e.code == 400 and "think" in detail.lower():
                body.pop("think")  # this Ollama version or model has no thinking switch; retry without it
                continue
            hint = " Your graphics card may be out of memory. Try a smaller model (for example the 4B version)." if "memory" in detail.lower() else ""
            raise BrainError(f"Local model error ({e.code}): {detail}{hint}")
        except urllib.error.URLError:
            raise BrainError("Can't reach Ollama. Install it from ollama.com and make sure it is running, then try again.")
    text = strip_thinking(str(data.get("message", {}).get("content", "")))
    return text or "(The local model sent back an empty reply.)"


def status():
    cfg = effective_cfg()
    running, installed = False, []
    try:
        tags = http_json(cfg["ollama_url"].rstrip("/") + "/api/tags", timeout=2)
        installed = [m.get("name", "") for m in tags.get("models", [])]
        running = True
    except Exception:
        pass
    key = str(cfg.get("anthropic_api_key", "")).strip()
    want = cfg["local_model"]
    return {
        "claude_ready": bool(key),
        "key_hint": ("\u2022\u2022\u2022\u2022 " + key[-4:]) if len(key) >= 8 else "",
        "claude_model": cfg["claude_model"],
        "ollama_running": running,
        "local_model": want,
        "local_installed": want in installed or (":" not in want and want + ":latest" in installed),
        "installed_models": installed,
        "ollama_url": cfg["ollama_url"],
        "user_name": cfg["user_name"],
    }


# ----------------------------------------------------------------- server
class Handler(BaseHTTPRequestHandler):
    server_version = "Jarvis/1.0"

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def _allowed(self):
        port = self.server.server_address[1]
        if self.headers.get("Host", "") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return False
        origin = self.headers.get("Origin")
        return not origin or origin in (f"http://127.0.0.1:{port}", f"http://localhost:{port}")

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if not self._allowed():
            return self._send(403, {"error": "Forbidden"})
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            return self._send(200, (BASE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path in ("/icon.png", "/favicon.ico"):
            name, ctype = ("icon.png", "image/png") if path == "/icon.png" else ("jarvis.ico", "image/x-icon")
            f = BASE / name
            if f.exists():
                return self._send(200, f.read_bytes(), ctype)
        if path == "/api/status":
            return self._send(200, status())
        return self._send(404, {"error": "Not found"})

    def do_POST(self):
        if not self._allowed():
            return self._send(403, {"error": "Forbidden"})
        if "application/json" not in self.headers.get("Content-Type", ""):
            return self._send(415, {"error": "Expected JSON"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > 1_000_000:
            return self._send(400, {"error": "Bad request size"})
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            return self._send(400, {"error": "Bad JSON"})
        path = self.path.split("?")[0]

        if path == "/api/chat":
            cfg = effective_cfg()
            msgs = clean_messages(payload.get("messages"), cfg["max_history"])
            if not msgs:
                return self._send(400, {"error": "Nothing to answer yet."})
            brain = payload.get("brain")
            try:
                if brain == "claude":
                    reply = ask_claude(cfg, msgs)
                elif brain == "local":
                    reply = ask_local(cfg, msgs)
                else:
                    raise BrainError("Unknown brain selected.")
            except BrainError as e:
                return self._send(502, {"error": str(e)})
            except Exception as e:
                return self._send(500, {"error": f"Unexpected problem: {e}"})
            return self._send(200, {"reply": reply, "brain": brain})

        if path == "/api/config":
            updates = {}
            for k in EDITABLE:
                v = payload.get(k)
                if isinstance(v, str):
                    v = v.strip()
                    if k == "anthropic_api_key" and not v:
                        continue  # blank means "leave my saved key alone"
                    if k == "ollama_url" and not v.startswith(("http://", "https://")):
                        return self._send(400, {"error": "Ollama address must start with http://"})
                    if v or k == "user_name":
                        updates[k] = v
            if payload.get("clear_key") is True:
                updates["anthropic_api_key"] = ""
            write_file_cfg(updates)
            return self._send(200, status())

        return self._send(404, {"error": "Not found"})


def main():
    cfg = effective_cfg()
    port = int(cfg["port"])
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError:
        print(f"Port {port} is already in use. Is JARVIS already running in another window? (Sound Deck uses 8765, Jarvis uses 8766.)")
        sys.exit(1)
    url = f"http://127.0.0.1:{port}"
    print("JARVIS is online.")
    print(f"Open {url} in Chrome or Edge (voice needs one of them).")
    print("Leave this window open while you use JARVIS. Press Ctrl+C to shut down.")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nJARVIS shutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
