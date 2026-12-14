"""Bounded deterministic result cache, incremental symbol index, and prefix builder."""
from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from typing import Any

FORBIDDEN_CACHE_CLASSES: frozenset[str] = frozenset({
    "side_effect",
    "permission_decision",
    "live_telemetry",
    "credential",
    "market_quote",
    "approval",
})

ALLOWED_CACHE_CLASSES: frozenset[str] = frozenset({
    "read_only_analysis",
    "ast_summary",
    "schema_validation",
    "static_doc",
    "deterministic_build",
    "negative_lookup",
})

_SKIP_DIRS: frozenset[str] = frozenset({
    ".git",
    "__pycache__",
    ".runtime",
    "build",
    "dist",
    "node_modules",
    ".venv",
    "venv",
})

_LANGUAGE_BY_SUFFIX: dict[str, str] = {
    ".py": "python",
    ".c": "c",
    ".h": "c",
    ".cc": "cpp",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".rs": "rust",
    ".go": "go",
    ".js": "javascript",
    ".ts": "typescript",
}

_SYMBOL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("class", re.compile(r"^\s*(?:export\s+)?(?:pub\s+)?(class|struct|enum)\s+([A-Za-z_][A-Za-z0-9_]*)")),
    ("function", re.compile(r"^\s*(?:export\s+)?(?:async\s+)?(?:pub\s+(?:\([^)]+\)\s+)?)?(?:fn|func|function)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")),
    ("function", re.compile(r"^\s*(?:static\s+|inline\s+|virtual\s+|constexpr\s+)*(?:[A-Za-z_][A-Za-z0-9_:<>*&\s]+?)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\([^;]*\)\s*(?:const\s*)?(?:noexcept\s*)?\{?\s*$")),
)


def _open_sqlite(db_path: Path) -> sqlite3.Connection:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15.0)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA temp_store=MEMORY")
    return conn


class DeterministicResultCache:
    """Bounded SQLite WAL cache for pure read-only results with strict scope isolation."""

    def __init__(
        self,
        db_path: Path,
        *,
        max_bytes: int = 16 * 1024 * 1024,
        default_ttl_seconds: int = 3600,
        negative_ttl_seconds: int = 120,
    ) -> None:
        if max_bytes <= 0 or default_ttl_seconds <= 0 or negative_ttl_seconds <= 0:
            raise ValueError("Cache limits and TTLs must be positive.")
        self.db_path = Path(db_path)
        self.max_bytes = int(max_bytes)
        self.default_ttl_seconds = int(default_ttl_seconds)
        self.negative_ttl_seconds = int(negative_ttl_seconds)
        self.conn = _open_sqlite(self.db_path)
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS result_cache (
                cache_key TEXT NOT NULL,
                scope_id TEXT NOT NULL,
                source_revision TEXT NOT NULL,
                cache_class TEXT NOT NULL,
                value_json TEXT NOT NULL,
                byte_size INTEGER NOT NULL,
                created_at REAL NOT NULL,
                expires_at REAL NOT NULL,
                last_accessed_at REAL NOT NULL,
                PRIMARY KEY (cache_key, scope_id, source_revision)
            );
            CREATE INDEX IF NOT EXISTS idx_result_cache_lru
                ON result_cache(last_accessed_at, created_at);
            CREATE TABLE IF NOT EXISTS cache_metrics (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                hits INTEGER NOT NULL DEFAULT 0,
                misses INTEGER NOT NULL DEFAULT 0,
                evictions INTEGER NOT NULL DEFAULT 0
            );
            INSERT OR IGNORE INTO cache_metrics(id, hits, misses, evictions) VALUES (1, 0, 0, 0);
            """
        )
        self.conn.commit()

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def __enter__(self) -> DeterministicResultCache:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    @staticmethod
    def build_cache_key(
        *,
        request_kind: str,
        payload: Any,
        policy_hash: str,
        tool_version: str,
        source_revision: str,
        scope_id: str,
    ) -> str:
        if not str(request_kind).strip() or not str(scope_id).strip() or not str(source_revision).strip():
            raise ValueError("request_kind, scope_id, and source_revision are required.")
        canonical = json.dumps(
            {
                "payload": payload,
                "policy_hash": policy_hash,
                "request_kind": request_kind,
                "scope_id": scope_id,
                "source_revision": source_revision,
                "tool_version": tool_version,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _evict_for_budget(self, incoming_bytes: int, key: str, scope_id: str, source_revision: str, now: float) -> int:
        self.conn.execute("DELETE FROM result_cache WHERE expires_at <= ?", (now,))
        used_row = self.conn.execute(
            "SELECT COALESCE(SUM(byte_size), 0) FROM result_cache WHERE NOT (cache_key=? AND scope_id=? AND source_revision=?)",
            (key, scope_id, source_revision),
        ).fetchone()
        used = int(used_row[0]) if used_row else 0
        evicted = 0
        while used + incoming_bytes > self.max_bytes:
            victim = self.conn.execute(
                """
                SELECT cache_key, scope_id, source_revision, byte_size
                FROM result_cache
                WHERE NOT (cache_key=? AND scope_id=? AND source_revision=?)
                ORDER BY last_accessed_at ASC, created_at ASC, rowid ASC
                LIMIT 1
                """,
                (key, scope_id, source_revision),
            ).fetchone()
            if victim is None:
                break
            self.conn.execute(
                "DELETE FROM result_cache WHERE cache_key=? AND scope_id=? AND source_revision=?",
                victim[:3],
            )
            used -= int(victim[3])
            evicted += 1
        if evicted:
            self.conn.execute("UPDATE cache_metrics SET evictions = evictions + ? WHERE id = 1", (evicted,))
        return evicted

    def put(
        self,
        key: str,
        value: Any,
        *,
        cache_class: str,
        scope_id: str,
        source_revision: str,
        ttl_seconds: int | None = None,
        now: float | None = None,
    ) -> dict[str, Any]:
        if cache_class in FORBIDDEN_CACHE_CLASSES or cache_class not in ALLOWED_CACHE_CLASSES:
            raise ValueError(f"Unsupported or forbidden cache class: {cache_class!r}")
        if not str(key).strip() or not str(scope_id).strip() or not str(source_revision).strip():
            raise ValueError("key, scope_id, and source_revision must be non-empty.")

        encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        size = len(encoded.encode("utf-8"))
        if size > self.max_bytes:
            raise ValueError(f"Entry size ({size} bytes) exceeds cache max_bytes ({self.max_bytes}).")

        default_ttl = self.negative_ttl_seconds if cache_class == "negative_lookup" else self.default_ttl_seconds
        ttl = int(default_ttl if ttl_seconds is None else ttl_seconds)
        if ttl <= 0:
            raise ValueError("ttl_seconds must be positive.")

        ts = float(time.time() if now is None else now)
        evicted = self._evict_for_budget(size, key, scope_id, source_revision, ts)
        self.conn.execute(
            """
            INSERT OR REPLACE INTO result_cache(
                cache_key, scope_id, source_revision, cache_class, value_json,
                byte_size, created_at, expires_at, last_accessed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (key, scope_id, source_revision, cache_class, encoded, size, ts, ts + ttl, ts),
        )
        self.conn.commit()
        return {"stored": True, "byte_size": size, "evictions": evicted, "expires_at": ts + ttl}

    def get(
        self,
        key: str,
        *,
        scope_id: str,
        source_revision: str,
        now: float | None = None,
    ) -> dict[str, Any]:
        ts = float(time.time() if now is None else now)
        row = self.conn.execute(
            """
            SELECT cache_class, value_json, byte_size, expires_at
            FROM result_cache
            WHERE cache_key=? AND scope_id=? AND source_revision=?
            """,
            (key, scope_id, source_revision),
        ).fetchone()
        if row is None:
            self.conn.execute("UPDATE cache_metrics SET misses = misses + 1 WHERE id = 1")
            self.conn.commit()
            return {"hit": False, "reason": "miss"}

        cache_class, value_json, byte_size, expires_at = row
        if float(expires_at) <= ts:
            self.conn.execute(
                "DELETE FROM result_cache WHERE cache_key=? AND scope_id=? AND source_revision=?",
                (key, scope_id, source_revision),
            )
            self.conn.execute("UPDATE cache_metrics SET misses = misses + 1 WHERE id = 1")
            self.conn.commit()
            return {"hit": False, "reason": "expired"}

        self.conn.execute(
            "UPDATE result_cache SET last_accessed_at=? WHERE cache_key=? AND scope_id=? AND source_revision=?",
            (ts, key, scope_id, source_revision),
        )
        self.conn.execute("UPDATE cache_metrics SET hits = hits + 1 WHERE id = 1")
        self.conn.commit()
        return {
            "hit": True,
            "value": json.loads(value_json),
            "cache_class": cache_class,
            "source_revision": source_revision,
            "byte_size": int(byte_size),
        }

    def invalidate_scope(self, scope_id: str) -> int:
        cur = self.conn.execute("DELETE FROM result_cache WHERE scope_id=?", (scope_id,))
        self.conn.commit()
        return int(cur.rowcount)

    def invalidate_revision(self, scope_id: str, source_revision: str) -> int:
        cur = self.conn.execute(
            "DELETE FROM result_cache WHERE scope_id=? AND source_revision=?",
            (scope_id, source_revision),
        )
        self.conn.commit()
        return int(cur.rowcount)

    def stats(self) -> dict[str, Any]:
        counts = self.conn.execute("SELECT COUNT(*), COALESCE(SUM(byte_size), 0) FROM result_cache").fetchone()
        metrics = self.conn.execute("SELECT hits, misses, evictions FROM cache_metrics WHERE id = 1").fetchone()
        hits = int(metrics[0]) if metrics else 0
        misses = int(metrics[1]) if metrics else 0
        evictions = int(metrics[2]) if metrics else 0
        total_lookups = hits + misses
        return {
            "entries": int(counts[0]) if counts else 0,
            "bytes_used": int(counts[1]) if counts else 0,
            "max_bytes": self.max_bytes,
            "hits": hits,
            "misses": misses,
            "evictions": evictions,
            "hit_rate": round(hits / total_lookups, 4) if total_lookups else 0.0,
        }


def _extract_python_symbols(source: str) -> list[dict[str, Any]]:
    tree = ast.parse(source)
    symbols: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            end_line = int(getattr(node, "end_lineno", node.lineno))
            symbols.append({
                "name": node.name,
                "kind": "class",
                "start_line": int(node.lineno),
                "end_line": end_line,
                "signature": f"class {node.name}",
            })
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_line = int(getattr(node, "end_lineno", node.lineno))
            args = [a.arg for a in node.args.args]
            prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
            symbols.append({
                "name": node.name,
                "kind": "function",
                "start_line": int(node.lineno),
                "end_line": end_line,
                "signature": f"{prefix} {node.name}({', '.join(args)})",
            })
    symbols.sort(key=lambda item: (item["start_line"], item["name"]))
    return symbols


def _extract_regex_symbols(source: str) -> list[dict[str, Any]]:
    lines = source.splitlines()
    symbols: list[dict[str, Any]] = []
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith(("//", "/*", "*", "#")):
            continue
        for kind, pattern in _SYMBOL_PATTERNS:
            match = pattern.match(line)
            if not match:
                continue
            name = match.group(match.lastindex or 1)
            if name in ("if", "for", "while", "switch", "catch", "return"):
                break
            symbols.append({
                "name": name,
                "kind": match.group(1) if kind == "class" else kind,
                "start_line": idx,
                "end_line": min(len(lines), idx + 15),
                "signature": stripped[:140],
            })
            break
    return symbols


def _extract_symbols(source: str, language: str) -> list[dict[str, Any]]:
    if language == "python":
        try:
            return _extract_python_symbols(source)
        except SyntaxError:
            return []
    return _extract_regex_symbols(source)


def _iter_indexable_files(root: Path, max_files: int) -> list[tuple[str, Path, str]]:
    found: list[tuple[str, Path, str]] = []
    for cur, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in sorted(dirs) if d not in _SKIP_DIRS]
        for filename in sorted(files):
            fp = Path(cur) / filename
            if fp.is_symlink():
                continue
            lang = _LANGUAGE_BY_SUFFIX.get(fp.suffix.lower())
            if lang is None:
                continue
            rel = fp.relative_to(root).as_posix()
            found.append((rel, fp, lang))
            if len(found) >= max_files:
                return found
    return found


def _slice_bounded_excerpt(lines: list[str], lo: int, hi: int, max_chars: int) -> tuple[str, int]:
    kept: list[str] = []
    used = 0
    clipped_end = lo
    for ln in range(lo, hi + 1):
        entry = f"{ln}: {lines[ln - 1]}"
        add_len = len(entry) + (1 if kept else 0)
        if used + add_len > max_chars:
            if not kept:
                kept.append(entry[:max_chars])
                clipped_end = ln
            break
        kept.append(entry)
        used += add_len
        clipped_end = ln
    return "\n".join(kept), clipped_end


class IncrementalSymbolIndex:
    """Disposable incremental SQLite index for focused low-token code retrieval."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.conn = _open_sqlite(self.db_path)
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS indexed_files (
                rel_path TEXT PRIMARY KEY,
                sha256 TEXT NOT NULL,
                language TEXT NOT NULL,
                line_count INTEGER NOT NULL,
                indexed_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS symbols (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rel_path TEXT NOT NULL,
                name TEXT NOT NULL,
                kind TEXT NOT NULL,
                start_line INTEGER NOT NULL,
                end_line INTEGER NOT NULL,
                signature TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_symbols_rel_path ON symbols(rel_path);
            CREATE INDEX IF NOT EXISTS idx_symbols_name ON symbols(name);
            """
        )
        self.conn.commit()

    def close(self) -> None:
        if self.conn is not None:
            self.conn.close()
            self.conn = None

    def __enter__(self) -> IncrementalSymbolIndex:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def update_directory(self, root: Path, *, max_files: int = 500) -> dict[str, int]:
        root_dir = Path(root)
        if not root_dir.is_dir() or root_dir.is_symlink():
            raise ValueError("Target root must be an existing non-symlink directory.")
        existing = {
            row[0]: row[1]
            for row in self.conn.execute("SELECT rel_path, sha256 FROM indexed_files").fetchall()
        }
        seen: set[str] = set()
        indexed = 0
        reused = 0
        now = time.time()

        for rel, fp, lang in _iter_indexable_files(root_dir, max_files):
            seen.add(rel)
            try:
                raw_bytes = fp.read_bytes()
            except OSError:
                continue
            digest = hashlib.sha256(raw_bytes).hexdigest()
            if existing.get(rel) == digest:
                reused += 1
                continue
            text = raw_bytes.decode("utf-8", errors="replace")
            symbols = _extract_symbols(text, lang)
            self.conn.execute(
                "INSERT OR REPLACE INTO indexed_files(rel_path, sha256, language, line_count, indexed_at) VALUES(?,?,?,?,?)",
                (rel, digest, lang, len(text.splitlines()), now),
            )
            self.conn.execute("DELETE FROM symbols WHERE rel_path=?", (rel,))
            self.conn.executemany(
                "INSERT INTO symbols(rel_path, name, kind, start_line, end_line, signature) VALUES(?,?,?,?,?,?)",
                [(rel, s["name"], s["kind"], s["start_line"], s["end_line"], s["signature"]) for s in symbols],
            )
            indexed += 1

        stale = [path for path in existing if path not in seen]
        for path in stale:
            self.conn.execute("DELETE FROM symbols WHERE rel_path=?", (path,))
            self.conn.execute("DELETE FROM indexed_files WHERE rel_path=?", (path,))
        self.conn.commit()

        total_files = self.conn.execute("SELECT COUNT(*) FROM indexed_files").fetchone()[0]
        total_symbols = self.conn.execute("SELECT COUNT(*) FROM symbols").fetchone()[0]
        return {
            "indexed": indexed,
            "reused": reused,
            "removed": len(stale),
            "total_files": int(total_files),
            "total_symbols": int(total_symbols),
        }

    def _score_symbols(self, query_terms: list[str]) -> list[tuple[int, str, str, int, int, str]]:
        terms = [t.strip().lower() for t in query_terms if t and t.strip()]
        if not terms:
            return []
        rows = self.conn.execute(
            "SELECT rel_path, name, kind, start_line, end_line, signature FROM symbols"
        ).fetchall()
        scored: list[tuple[int, str, str, str, int, int, str]] = []
        for rel_path, name, kind, start_line, end_line, signature in rows:
            low_name = name.lower()
            low_sig = signature.lower()
            score = 0
            for term in terms:
                if low_name == term:
                    score += 4
                elif term in low_name:
                    score += 2
                elif term in low_sig or term in rel_path.lower():
                    score += 1
            if score > 0:
                scored.append((score, rel_path, name, kind, int(start_line), int(end_line), signature))
        scored.sort(key=lambda item: (-item[0], item[1], item[4], item[2]))
        return [(s, r, n, sl, el, sig) for s, r, n, _k, sl, el, sig in scored]

    def extract_focused_context(
        self,
        root: Path,
        query_terms: list[str],
        *,
        max_chars: int = 4000,
        context_lines: int = 3,
    ) -> dict[str, Any]:
        if max_chars <= 0:
            raise ValueError("max_chars must be positive.")
        root_dir = Path(root)
        matches = self._score_symbols(query_terms)
        snippets: list[dict[str, Any]] = []
        matched_meta: list[dict[str, Any]] = []
        total_chars = 0
        truncated = False
        file_lines_cache: dict[str, list[str]] = {}
        fallback_candidate: tuple[str, str, int, int, str, int, int, list[str]] | None = None

        for _score, rel_path, name, start_line, end_line, signature in matches:
            fp = root_dir / rel_path
            if fp.is_symlink() or not fp.is_file():
                continue
            if rel_path not in file_lines_cache:
                file_lines_cache[rel_path] = fp.read_text(encoding="utf-8", errors="replace").splitlines()
            lines = file_lines_cache[rel_path]
            lo = max(1, start_line - max(0, context_lines))
            hi = min(len(lines), end_line + max(0, context_lines))
            excerpt = "\n".join(f"{ln}: {lines[ln - 1]}" for ln in range(lo, hi + 1))
            if total_chars + len(excerpt) > max_chars:
                truncated = True
                if fallback_candidate is None:
                    fallback_candidate = (rel_path, name, start_line, end_line, signature, lo, hi, lines)
                continue
            total_chars += len(excerpt)
            matched_meta.append({
                "rel_path": rel_path,
                "name": name,
                "start_line": start_line,
                "end_line": end_line,
                "signature": signature,
            })
            snippets.append({"rel_path": rel_path, "start_line": lo, "end_line": hi, "content": excerpt})

        if not snippets and fallback_candidate is not None:
            rel_path, name, start_line, end_line, signature, lo, hi, lines = fallback_candidate
            clipped, clipped_end = _slice_bounded_excerpt(lines, lo, hi, max_chars)
            total_chars = len(clipped)
            matched_meta.append({
                "rel_path": rel_path,
                "name": name,
                "start_line": start_line,
                "end_line": end_line,
                "signature": signature,
            })
            snippets.append({"rel_path": rel_path, "start_line": lo, "end_line": clipped_end, "content": clipped})

        return {
            "matched_symbols": matched_meta,
            "snippets": snippets,
            "total_chars": total_chars,
            "truncated": truncated,
        }


class StablePromptPrefixBuilder:
    """Deterministic prompt serializer separating cacheable static prefix from dynamic suffix."""

    @staticmethod
    def build(
        *,
        system_policy: str,
        tool_schemas: list[dict[str, Any]] | None = None,
        project_constraints: list[str] | None = None,
        task_packet: dict[str, Any],
        focused_context: str = "",
        run_timestamp: str = "",
    ) -> dict[str, Any]:
        prefix_payload = {
            "system_policy": str(system_policy),
            "tool_schemas": tool_schemas or [],
            "project_constraints": list(project_constraints or []),
        }
        prefix = json.dumps(prefix_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        suffix_payload = {
            "task_packet": task_packet,
            "focused_context": str(focused_context),
            "run_timestamp": str(run_timestamp),
        }
        suffix = json.dumps(suffix_payload, sort_keys=True, indent=2, ensure_ascii=False)
        full_prompt = f"{prefix}\n\n{suffix}"
        return {
            "prefix": prefix,
            "suffix": suffix,
            "full_prompt": full_prompt,
            "prefix_hash": hashlib.sha256(prefix.encode("utf-8")).hexdigest(),
            "prefix_chars": len(prefix),
            "suffix_chars": len(suffix),
        }
