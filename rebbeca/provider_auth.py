"""Portable browser-based provider authentication and credential vault manager."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import select
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import uuid
from typing import Any

_ANSI_RE = re.compile(r"\x1b(?:\][^\x07\x1b]*(?:\x07|\x1b\\)|\[[0-9;?<>]*[ -/]*[@-~]|[@-Z\\-_])")
_URL_RE = re.compile(r"https://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+")
_DEVICE_CODE_RE = re.compile(r"\b([A-Z0-9]{4,5}-[A-Z0-9]{4,5})\b")

SUPPORTED_KEYS: dict[str, dict[str, str]] = {
    "gemini_api_key": {"filename": "gemini.key", "label": "Google Gemini API / Antigravity"},
    "openai_api_key": {"filename": "openai.key", "label": "OpenAI / Codex API Key"},
    "anthropic_api_key": {"filename": "anthropic.key", "label": "Anthropic / Claude API Key"},
    "github_token": {"filename": "github.token", "label": "GitHub Personal Token"},
    "telegram_token": {"filename": "telegram.token", "label": "Telegram Bot Token"},
}

OAUTH_CLI_SPECS: dict[str, dict[str, Any]] = {
    "codex_cli": {"binary": "codex", "label": "Codex CLI (ChatGPT Device Auth)"},
    "gemini_cli": {"binary": "gemini", "label": "Gemini CLI (Google OAuth)"},
    "claude_cli": {"binary": "claude", "label": "Claude Code (OAuth)"},
}


class ProviderAuthManager:
    """Manages provider credentials (0600 files) and interactive Web UI logins without CLI."""

    def __init__(self, data_dir: Path, secrets_dir: Path | None = None) -> None:
        self.data_dir = Path(data_dir).absolute()
        self.secrets_dir = Path(secrets_dir) if secrets_dir else (self.data_dir / "secrets")
        self.secrets_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.secrets_dir, 0o700)
        self._lock = threading.Lock()
        self._sessions: dict[str, dict[str, Any]] = {}

    def _secret_path(self, provider: str) -> Path:
        if provider not in SUPPORTED_KEYS:
            raise ValueError(f"Unsupported provider key: {provider}")
        return self.secrets_dir / SUPPORTED_KEYS[provider]["filename"]

    def save_key(self, provider: str, value: str) -> dict[str, Any]:
        clean = str(value or "").strip()
        if not clean or len(clean) > 4096 or any(ord(ch) < 33 or ord(ch) >= 127 for ch in clean):
            raise ValueError("Invalid secret format (must be printable single-line ASCII).")
        target = self._secret_path(provider)
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=f".{target.name}.", dir=target.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                if hasattr(os, 'fchmod'): os.fchmod(stream.fileno(), 0o600)
                stream.write((clean + "\n").encode("ascii"))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, target)
        finally:
            Path(tmp).unlink(missing_ok=True)
        digest = hashlib.sha256(clean.encode("ascii")).hexdigest()[:12]
        return {"provider": provider, "configured": True, "sha12": digest}

    def delete_key(self, provider: str) -> dict[str, Any]:
        target = self._secret_path(provider)
        existed = target.exists()
        target.unlink(missing_ok=True)
        return {"provider": provider, "deleted": existed, "configured": False}

    def status_snapshot(self) -> dict[str, Any]:
        providers: dict[str, Any] = {}
        for key_id, meta in SUPPORTED_KEYS.items():
            path = self.secrets_dir / meta["filename"]
            configured = False
            sha12 = ""
            updated_at = 0
            if path.is_file() and not path.is_symlink():
                info = path.stat()
                if ((os.name != 'posix') or stat.S_IMODE(info.st_mode) == 0o600) and info.st_size > 0:
                    raw = path.read_bytes().strip()
                    if raw:
                        configured = True
                        sha12 = hashlib.sha256(raw).hexdigest()[:12]
                        updated_at = int(info.st_mtime)
            providers[key_id] = {
                "provider": key_id,
                "label": meta["label"],
                "kind": "secret",
                "configured": configured,
                "sha12": sha12,
                "updated_at": updated_at,
            }
        for cli_id, meta in OAUTH_CLI_SPECS.items():
            bin_path = shutil.which(meta["binary"])
            providers[cli_id] = {
                "provider": cli_id,
                "label": meta["label"],
                "kind": "oauth_cli",
                "installed": bool(bin_path),
            }
        with self._lock:
            sessions = {k: self._session_view(k) for k in sorted(self._sessions)}
        return {"at": int(time.time()), "providers": providers, "sessions": sessions}

    def _session_view(self, provider: str) -> dict[str, Any] | None:
        s = self._sessions.get(provider)
        if not s:
            return None
        return {
            "session_id": s["session_id"],
            "provider": provider,
            "status": s["status"],
            "auth_url": s.get("auth_url", ""),
            "user_code": s.get("user_code", ""),
            "needs_code_input": bool(s.get("needs_code_input")),
            "message": s.get("message", ""),
        }

    def _stop_session(self, s: dict[str, Any]) -> None:
        proc = s.get("proc")
        if proc and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=2.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        mfd = s.get("master_fd", -1)
        if isinstance(mfd, int) and mfd >= 0:
            try:
                os.close(mfd)
            except OSError:
                pass
            s["master_fd"] = -1

    def _watch_session(self, provider: str, sess: dict[str, Any]) -> None:
        proc = sess["proc"]
        raw = ""
        try:
            while True:
                if sess["status"] == "CANCELLED":
                    break
                mfd = sess.get("master_fd", -1)
                if not isinstance(mfd, int) or mfd < 0:
                    break
                try:
                    rl, _, _ = select.select([mfd], [], [], 0.25)
                except (ValueError, OSError):
                    break
                got = False
                if rl:
                    try:
                        chunk = os.read(mfd, 4096)
                    except OSError:
                        chunk = b""
                    if chunk:
                        got = True
                        raw = (raw + _ANSI_RE.sub("", chunk.decode("utf-8", errors="replace")))[-8192:]
                        with self._lock:
                            urls = _URL_RE.findall(raw)
                            if urls:
                                sess["auth_url"] = urls[-1].rstrip(".,)")
                            if provider == "codex_cli":
                                m = _DEVICE_CODE_RE.search(raw)
                                if m:
                                    sess["user_code"] = m.group(1)
                            if sess["status"] == "STARTING" and (sess.get("auth_url") or sess.get("user_code")):
                                sess["status"] = "WAITING_AUTH"
                                sess["message"] = "Open the authorization URL to sign in."
                rc = proc.poll()
                if rc is not None and not got:
                    with self._lock:
                        if sess["status"] != "CANCELLED":
                            sess["status"] = "COMPLETED" if rc == 0 else "FAILED"
                            sess["message"] = "Authentication completed." if rc == 0 else f"Exited with code {rc}."
                    break
        finally:
            self._stop_session(sess)
            sdir = sess.get("stage_dir")
            if isinstance(sdir, Path) and sdir.exists():
                shutil.rmtree(sdir, ignore_errors=True)

    def start_oauth_login(self, provider: str) -> dict[str, Any]:
        if provider not in OAUTH_CLI_SPECS:
            raise ValueError("Unsupported OAuth provider.")
        if os.name != "posix":
            raise RuntimeError("Browser-based CLI sign-in requires a POSIX terminal. Use the provider's CLI to sign in.")
        import pty

        bin_path = shutil.which(OAUTH_CLI_SPECS[provider]["binary"])
        if not bin_path:
            raise RuntimeError(f"CLI binary '{OAUTH_CLI_SPECS[provider]['binary']}' not installed on PATH.")
        with self._lock:
            old = self._sessions.get(provider)
            if old:
                old["status"] = "CANCELLED"
                self._stop_session(old)
        stage = Path(tempfile.mkdtemp(prefix=f"rebbeca-oauth-{provider}-"))
        env = {"PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"), "HOME": str(stage), "NO_COLOR": "1", "NO_BROWSER": "true"}
        if provider == "codex_cli":
            cmd = [bin_path, "login", "--device-auth"]
            env["CODEX_HOME"] = str(stage)
        elif provider == "gemini_cli":
            cmd = [bin_path]
        else:
            cmd = [bin_path, "auth", "login", "--claudeai"]
            env["BROWSER"] = "echo"
        mfd, sfd = pty.openpty()
        try:
            proc = subprocess.Popen(cmd, cwd=str(stage), env=env, stdin=sfd, stdout=sfd, stderr=sfd, close_fds=True, start_new_session=True)
        except Exception:
            os.close(mfd)
            os.close(sfd)
            shutil.rmtree(stage, ignore_errors=True)
            raise
        os.close(sfd)
        sess = {
            "session_id": uuid.uuid4().hex[:12],
            "provider": provider,
            "status": "STARTING",
            "auth_url": "",
            "user_code": "",
            "needs_code_input": provider in ("gemini_cli", "claude_cli"),
            "message": "Starting browser authentication session...",
            "proc": proc,
            "master_fd": mfd,
            "stage_dir": stage,
        }
        with self._lock:
            self._sessions[provider] = sess
        threading.Thread(target=self._watch_session, args=(provider, sess), daemon=True).start()
        return self._session_view(provider) or {}

    def submit_code(self, provider: str, code: str) -> dict[str, Any]:
        clean = str(code or "").strip()
        if not clean or len(clean) > 2048 or "\x00" in clean or "\n" in clean or "\r" in clean:
            raise ValueError("Invalid authorization code.")
        with self._lock:
            sess = self._sessions.get(provider)
            if not sess or sess.get("status") not in ("STARTING", "WAITING_AUTH"):
                raise ValueError("No active login session waiting for a code.")
            mfd = sess.get("master_fd", -1)
            if not isinstance(mfd, int) or mfd < 0:
                raise ValueError("Login input stream closed.")
            os.write(mfd, (clean + "\r\n").encode("utf-8"))
            sess["message"] = "Authorization code submitted."
            sess["needs_code_input"] = False
            return self._session_view(provider) or {}

    def cancel_oauth_login(self, provider: str) -> dict[str, Any]:
        if provider not in OAUTH_CLI_SPECS:
            raise ValueError("Unsupported OAuth provider.")
        with self._lock:
            sess = self._sessions.get(provider)
            if not sess:
                return {"provider": provider, "status": "IDLE"}
            sess["status"] = "CANCELLED"
            sess["message"] = "Login cancelled."
            self._stop_session(sess)
            return self._session_view(provider) or {}
