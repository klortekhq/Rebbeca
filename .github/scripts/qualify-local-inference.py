"""Verify an installed REBBECA against a pinned local llama.cpp binary and model."""

import json
import os
import platform
import socket
import sqlite3
import subprocess
import time
import urllib.error
from contextlib import closing
from pathlib import Path

from rebbeca.local_llm import LocalInferenceAdapter, verify_artifact_sha256


def compare_sampling(adapter):
    observations = {0.2: [], 0.0: []}
    for trial in range(12):
        for temperature, answers in observations.items():
            started = time.monotonic()
            payload = adapter.complete(
                "Repeat exactly this word: READY", max_tokens=8, timeout=45,
                temperature=temperature,
            )
            answer = payload["choices"][0]["message"]["content"]
            tokens = payload["usage"]["completion_tokens"]
            matches = answer.strip().rstrip(".").casefold() == "ready" and 1 <= tokens <= 8
            answers.append((answer, matches))
            print(json.dumps({
                "trial": trial + 1,
                "temperature": temperature,
                "answer": answer,
                "output_tokens": tokens,
                "matches": matches,
                "request_seconds": round(time.monotonic() - started, 3),
            }), flush=True)
    if not all(matches for _, matches in observations[0.0]):
        raise RuntimeError("Greedy sampling failed the expected-response check")
    if len({answer for answer, _ in observations[0.0]}) != 1:
        raise RuntimeError("Greedy sampling produced different raw responses")


def main():
    root = Path(os.environ["QUALIFICATION_ROOT"])
    database_uri = (root / "state" / "state.sqlite3").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(database_uri, uri=True)) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        raise RuntimeError(f"SQLite integrity check failed: {integrity}")

    model_path = Path(os.environ["MODEL_PATH"])
    model = verify_artifact_sha256(model_path, os.environ["MODEL_SHA256"])
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    adapter = LocalInferenceAdapter(endpoint=f"http://127.0.0.1:{port}", offline_mode=True)
    log_path = root / "llama-server.log"
    with log_path.open("w+", encoding="utf-8") as log:
        server = subprocess.Popen(
            [
                os.environ["LLAMA_SERVER"], "--model", str(model_path),
                "--host", "127.0.0.1", "--port", str(port),
                "--alias", "local-default", "--device", "none", "--n-gpu-layers", "0",
                "--ctx-size", "512", "--threads", "2", "--parallel", "1",
            ],
            stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 75
            while time.monotonic() < deadline and server.poll() is None:
                try:
                    health = adapter.health(timeout=1)
                    if health["status"] == 200:
                        break
                except (urllib.error.URLError, TimeoutError):
                    pass
                time.sleep(0.25)
            else:
                raise RuntimeError(f"llama-server did not become ready, exit={server.poll()}")

            if platform.system() == "Darwin" and platform.machine() == "arm64":
                compare_sampling(adapter)

            started = time.monotonic()
            result = adapter.complete(
                "Repeat exactly this word: READY", max_tokens=8, timeout=45, temperature=0.0,
            )
            elapsed = time.monotonic() - started
            answer = result["choices"][0]["message"]["content"].strip()
            tokens = result["usage"]["completion_tokens"]
            if answer.rstrip(".").casefold() != "ready" or not 1 <= tokens <= 8:
                raise RuntimeError(f"Unexpected inference result: {answer!r}, tokens={tokens}")
            print(json.dumps({
                "system": platform.system(),
                "machine": platform.machine(),
                "python": platform.python_version(),
                "llama_build": os.environ["LLAMA_BUILD"],
                "device": "CPU",
                "model_sha256": model["sha256"],
                "model_bytes": model["bytes"],
                "sqlite_integrity": integrity,
                "health_status": health["status"],
                "answer": answer,
                "output_tokens": tokens,
                "request_seconds": round(elapsed, 3),
            }), flush=True)

            arithmetic = adapter.complete(
                "What is 2 + 3? Reply with only the digit.", max_tokens=8, timeout=45,
            )["choices"][0]["message"]["content"].strip()
            print(json.dumps({
                "arithmetic_answer": arithmetic,
                "arithmetic_correct": arithmetic in {"5", "5."},
            }), flush=True)
        except Exception:
            log.seek(0, os.SEEK_END)
            log.seek(max(0, log.tell() - 6000))
            print(log.buffer.read().decode("utf-8", errors="replace"))
            raise
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    main()
