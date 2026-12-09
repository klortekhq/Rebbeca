"""Loopback-only status & Web UI provider login API with operator credential and CSRF protection."""
import base64
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import re
import secrets
import stat
from urllib.parse import parse_qs, urlsplit

from .agents import PROVIDER_CATALOG, AgentStore
from .model_selector import get_selection_policy_snapshot, select_model_strategy
from .objectives import list_recent
from .provider_auth import ProviderAuthManager
from .status_page import APP_JS, render


def expected_authorization(directory):
    path = directory / "operator.token"
    if path.is_symlink():
        raise ValueError("operator.token must not be a symbolic link.")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if os.name == "posix":
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600):
                raise ValueError("operator.token must be a regular file owned by the operator with mode 0600.")
        elif not stat.S_ISREG(info.st_mode):
            raise ValueError("operator.token must be a regular file.")
        raw = stream.read(130).strip()
    if not re.fullmatch(rb"[A-Za-z0-9_-]{32,128}", raw):
        raise ValueError("operator.token must contain a random URL-safe token of at least 32 characters.")
    return b"Basic " + base64.b64encode(b"operator:" + raw)


def serve(core, directory, port, language):
    desired = expected_authorization(directory)
    csrf_token = secrets.token_urlsafe(32)
    auth_mgr = ProviderAuthManager(directory)
    agent_store = AgentStore(directory)

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(5)
            super().setup()

        def log_message(self, format, *args):
            pass

        def send_document(self, status, content, mime="text/plain; charset=utf-8", challenge=False):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; script-src 'self'; connect-src 'self'; "
                             "style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
            if challenge:
                self.send_header("WWW-Authenticate", 'Basic realm="Rebbeca local"')
            self.end_headers()
            self.wfile.write(content)

        def send_json(self, status, payload):
            self.send_document(status, json.dumps(payload).encode("utf-8"), "application/json")

        def _authorized(self):
            if self.headers.get("Host", "") not in {"127.0.0.1", f"127.0.0.1:{self.server.server_port}"}:
                self.send_document(400, b"Invalid host.\n")
                return False
            supplied = self.headers.get("Authorization", "").encode("latin-1")
            if not secrets.compare_digest(supplied, desired):
                self.send_document(401, b"Authorization required.\n", challenge=True)
                return False
            return True

        def do_GET(self):
            if not self._authorized():
                return
            parsed = urlsplit(self.path)
            route = parsed.path
            qs = parse_qs(parsed.query)
            if route == "/":
                self.send_document(200, render(core, language, csrf_token=csrf_token).encode("utf-8"), "text/html; charset=utf-8")
            elif route == "/app.js":
                self.send_document(200, APP_JS.encode("utf-8"), "application/javascript; charset=utf-8")
            elif route == "/api/v1/objectives":
                self.send_json(200, {"objectives": list_recent(core)})
            elif route == "/api/v1/auth/providers":
                self.send_json(200, auth_mgr.status_snapshot())
            elif route == "/api/agents":
                self.send_json(200, {"agents": agent_store.list_agents(), "available_providers": list(PROVIDER_CATALOG)})
            elif route == "/api/chat":
                aid = (qs.get("agent") or ["general"])[0]
                ag = agent_store.get_agent(aid) or agent_store.get_agent("general")
                msgs = agent_store.list_messages(ag["id"] if ag else aid)
                self.send_json(200, {"agent": ag, "messages": msgs})
            elif route == "/api/v1/model-selector/policy":
                self.send_json(200, get_selection_policy_snapshot())
            elif route == "/api/v1/model-selector/decide":
                try:
                    attempt = max(1, int((qs.get("attempt") or ["1"])[0]))
                    headroom = float((qs.get("headroom") or ["1.0"])[0])
                except (TypeError, ValueError):
                    return self.send_json(400, {"error": "Invalid numeric parameter."})
                decision = select_model_strategy(
                    provider=(qs.get("provider") or ["codex_cli"])[0],
                    stage=(qs.get("stage") or ["STAGED_IMPLEMENTATION"])[0],
                    tier=(qs.get("tier") or [""])[0],
                    title=(qs.get("title") or [""])[0],
                    prompt=(qs.get("prompt") or [""])[0],
                    attempt=attempt,
                    prior_error=(qs.get("prior_error") or [""])[0],
                    is_agentic=((qs.get("agentic") or ["0"])[0].lower() in ("1", "true", "yes")),
                    headroom_ratio=headroom,
                )
                self.send_json(200, decision)
            else:
                self.send_document(404, b"Not found.\n")

        def do_POST(self):
            if not self._authorized():
                return
            if not secrets.compare_digest(self.headers.get("X-Rebbeca-CSRF", ""), csrf_token):
                return self.send_json(403, {"error": "Invalid CSRF token."})
            try:
                length = int(self.headers.get("Content-Length") or "0")
                if not 0 < length <= 16384:
                    return self.send_json(413, {"error": "Invalid body size."})
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(body, dict):
                    raise ValueError("JSON object required.")
                prov = str(body.get("provider") or "").strip()
                if self.path == "/api/agents":
                    act = str(body.get("action") or "").strip()
                    if act == "create":
                        return self.send_json(201, {"agent": agent_store.create_agent(body)})
                    if act == "update":
                        return self.send_json(200, {"agent": agent_store.update_agent(str(body.get("id") or ""), body)})
                    if act == "delete":
                        return self.send_json(200, agent_store.delete_agent(str(body.get("id") or "")))
                    if act == "clear_thread":
                        return self.send_json(200, agent_store.clear_thread(str(body.get("id") or "general")))
                    raise ValueError("Unsupported agent action.")
                if self.path == "/api/chat":
                    msg = agent_store.post_message(
                        str(body.get("agent_id") or "general"),
                        str(body.get("content") or body.get("text") or ""),
                        workspace=str(body.get("workspace") or ""),
                    )
                    return self.send_json(201, msg)
                if self.path == "/api/v1/auth/save-key":
                    return self.send_json(200, auth_mgr.save_key(prov, str(body.get("secret") or "")))
                if self.path == "/api/v1/auth/delete-key":
                    return self.send_json(200, auth_mgr.delete_key(prov))
                if self.path == "/api/v1/auth/start":
                    return self.send_json(200, auth_mgr.start_oauth_login(prov))
                if self.path == "/api/v1/auth/submit-code":
                    return self.send_json(200, auth_mgr.submit_code(prov, str(body.get("code") or "")))
                if self.path == "/api/v1/auth/cancel":
                    return self.send_json(200, auth_mgr.cancel_oauth_login(prov))
                return self.send_json(404, {"error": "Not found."})
            except (ValueError, json.JSONDecodeError) as exc:
                return self.send_json(400, {"error": str(exc)})
            except RuntimeError as exc:
                return self.send_json(503, {"error": str(exc)})

    with HTTPServer(("127.0.0.1", port), Handler) as server:
        print(json.dumps({"listen": "127.0.0.1", "port": server.server_port, "csrf_token": csrf_token}), flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
