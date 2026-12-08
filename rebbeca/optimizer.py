"""Deterministic AST, SQLite query, security & tech-ROI analyzer for Rebbeca."""
from __future__ import annotations

import ast
from collections import defaultdict
import copy
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
from typing import Any

REWRITE_POLICY = "NO_REWRITE_WITHOUT_MEASURED_BENEFIT"

NATIVE_TECH_MATRIX: tuple[dict[str, Any], ...] = (
    {
        "technology": "Rust",
        "adopt_when": "Long-running hot loops (>100k ops/s) or memory-safe concurrent daemon bottlenecks proven by profiling",
        "skip_when": "CLI scripts, SQLite glue, and stdlib subprocess orchestrators already under 50 ms",
    },
    {
        "technology": "C++20",
        "adopt_when": "Existing C++/CMake engines, SIMD/rendering kernels, or system ABI bindings",
        "skip_when": "General automation services where Python stdlib + SQLite WAL already saturates I/O cleanly",
    },
    {
        "technology": "Zig",
        "adopt_when": "Cross-compiled minimal static binaries or C-ABI shim tools",
        "skip_when": "Mature Python/Rust targets without measured build-size or startup pressure",
    },
    {
        "technology": "WebAssembly",
        "adopt_when": "Untrusted deterministic browser/plugin sandboxing",
        "skip_when": "Native OS services needing direct POSIX descriptors and flock",
    },
)


class _AstNormalizer(ast.NodeTransformer):
    def visit_Name(self, node: ast.Name) -> ast.AST:
        return ast.copy_location(ast.Name(id="VAR", ctx=node.ctx), node)

    def visit_arg(self, node: ast.arg) -> ast.AST:
        return ast.copy_location(ast.arg(arg="ARG", annotation=None), node)

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        if isinstance(node.value, (int, float)):
            return ast.copy_location(ast.Constant(value=0), node)
        if isinstance(node.value, str):
            return ast.copy_location(ast.Constant(value="S"), node)
        return node


def _func_complexity(node: ast.AST) -> int:
    branches = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try, ast.ExceptHandler, ast.BoolOp, ast.IfExp)
    return 1 + sum(1 for child in ast.walk(node) if isinstance(child, branches))


def analyze_python_source(source: str, filename: str = "<memory>") -> dict[str, Any]:
    """Deterministically inspect Python code for complexity, duplicates, polling loops, bare excepts & security risks."""
    tree = ast.parse(source, filename=filename)
    loc = len(source.splitlines())
    hotspots: list[dict[str, Any]] = []
    bare_excepts: list[int] = []
    polling_loops: list[int] = []
    security_findings: list[dict[str, Any]] = []
    dup_buckets: dict[str, list[str]] = defaultdict(list)

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            comp = _func_complexity(node)
            span = (getattr(node, "end_lineno", node.lineno) - node.lineno + 1)
            if comp >= 12 or span >= 80:
                hotspots.append({"name": node.name, "line": node.lineno, "complexity": comp, "lines": span})
            if len(node.body) >= 4:
                clone = copy.deepcopy(node.body)
                wrapper = ast.Module(body=clone, type_ignores=[])
                _AstNormalizer().visit(wrapper)
                sig = hashlib.sha256(ast.dump(wrapper, include_attributes=False).encode("utf-8")).hexdigest()[:16]
                dup_buckets[sig].append(f"{node.name}:{node.lineno}")
        elif isinstance(node, ast.ExceptHandler) and node.type is None:
            bare_excepts.append(node.lineno)
        elif isinstance(node, ast.While):
            has_sleep = any(
                isinstance(ch, ast.Call) and getattr(getattr(ch, "func", None), "attr", "") == "sleep"
                for ch in ast.walk(node)
            )
            if has_sleep:
                polling_loops.append(node.lineno)
        elif isinstance(node, ast.Call):
            fn = node.func
            fn_name = fn.id if isinstance(fn, ast.Name) else (getattr(fn, "attr", ""))
            if fn_name in ("eval", "exec"):
                security_findings.append({"line": node.lineno, "issue": f"DYNAMIC_{fn_name.upper()}"})
            elif fn_name == "run":
                for kw in node.keywords:
                    if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        security_findings.append({"line": node.lineno, "issue": "SUBPROCESS_SHELL_TRUE"})

    duplicates = [{"signature": k, "occurrences": v} for k, v in dup_buckets.items() if len(v) >= 2]
    return {
        "file": filename,
        "loc": loc,
        "complexity_hotspots": hotspots,
        "duplicate_ast_groups": duplicates,
        "tight_polling_loops": polling_loops,
        "bare_excepts": bare_excepts,
        "security_findings": security_findings,
    }


def analyze_directory(root: Path, *, max_files: int = 200) -> dict[str, Any]:
    """Bounded AST sweep over all regular .py files under root."""
    skip = {".git", "__pycache__", ".runtime", "build", "dist", "node_modules"}
    reports: list[dict[str, Any]] = []
    for cur, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = [d for d in sorted(dirs) if d not in skip]
        for fn in sorted(names):
            if not fn.endswith(".py"):
                continue
            fp = Path(cur) / fn
            try:
                rep = analyze_python_source(fp.read_text(encoding="utf-8", errors="replace"), str(fp.relative_to(root)))
                reports.append(rep)
            except SyntaxError as exc:
                reports.append({"file": str(fp.relative_to(root)), "syntax_error": str(exc)})
            if len(reports) >= max_files:
                break
        if len(reports) >= max_files:
            break
    return {
        "files_scanned": len(reports),
        "total_loc": sum(int(r.get("loc", 0)) for r in reports),
        "complexity_hotspots": sum(len(r.get("complexity_hotspots", [])) for r in reports),
        "duplicate_ast_groups": sum(len(r.get("duplicate_ast_groups", [])) for r in reports),
        "tight_polling_loops": sum(len(r.get("tight_polling_loops", [])) for r in reports),
        "bare_excepts": sum(len(r.get("bare_excepts", [])) for r in reports),
        "security_findings": sum(len(r.get("security_findings", [])) for r in reports),
        "rewrite_policy": REWRITE_POLICY,
        "reports": reports,
    }


def profile_sqlite_queries(db_path: Path, queries: list[str]) -> dict[str, Any]:
    """Read-only SQLite EXPLAIN QUERY PLAN index coverage profiler."""
    results: list[dict[str, Any]] = []
    indexed = 0
    con = sqlite3.connect(f"file:{db_path.absolute()}?mode=ro", uri=True, timeout=5.0)
    try:
        for sql in queries:
            plan_rows = [str(r[-1]) for r in con.execute(f"EXPLAIN QUERY PLAN {sql}").fetchall()]
            uses_index = any("INDEX" in row.upper() for row in plan_rows)
            if uses_index:
                indexed += 1
            results.append({"sql": sql, "uses_index": uses_index, "plan": plan_rows})
    finally:
        con.close()
    total = len(queries)
    return {
        "queries_profiled": total,
        "indexed_queries": indexed,
        "coverage_pct": round((indexed / total) * 100.0, 1) if total else 100.0,
        "details": results,
    }


def evaluate_native_technology(technology: str, *, measured_latency_ms: float, bottleneck_proven: bool) -> dict[str, Any]:
    """Enforce NO_REWRITE_WITHOUT_MEASURED_BENEFIT before approving native rewrites."""
    admitted = bool(bottleneck_proven and measured_latency_ms >= 100.0)
    return {
        "technology": technology,
        "measured_latency_ms": measured_latency_ms,
        "bottleneck_proven": bottleneck_proven,
        "decision": "ADMIT_TARGETED_OPTIMIZATION" if admitted else "REJECT_UNJUSTIFIED_REWRITE",
        "policy": REWRITE_POLICY,
    }


class OptimizationLedger:
    """Verifier-gated append-only JSONL optimization log."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, mode=0o750, exist_ok=True)

    def record(self, *, entry_id: str, target: str, decision: str, verifier_passed: bool, action: str, metrics: dict[str, Any] | None = None) -> dict[str, Any]:
        if decision == "VERIFIED_APPLIED" and not verifier_passed:
            raise ValueError("VERIFIED_APPLIED requires verifier_passed=True")
        item = {
            "at": int(time.time()),
            "entry_id": entry_id,
            "target": target,
            "decision": decision,
            "verifier_passed": bool(verifier_passed),
            "action": action,
            "metrics": metrics or {},
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(item, ensure_ascii=False, sort_keys=True) + chr(10))
        return item

    def read_all(self) -> list[dict[str, Any]]:
        if not self.path.is_file():
            return []
        return [json.loads(ln) for ln in self.path.read_text(encoding="utf-8").splitlines() if ln.strip()]
