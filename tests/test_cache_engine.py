"""Tests for deterministic result caching, incremental symbol indexing & stable prefixes."""
from contextlib import closing
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from rebbeca.cache_engine import (
    FORBIDDEN_CACHE_CLASSES,
    DeterministicResultCache,
    IncrementalSymbolIndex,
    StablePromptPrefixBuilder,
)


class CacheEngineTests(unittest.TestCase):
    def test_deterministic_cache_isolation_expiry_and_lru(self):
        with tempfile.TemporaryDirectory(prefix="rebbeca-res-cache-") as td:
            db = Path(td) / "result_cache.sqlite3"
            key = DeterministicResultCache.build_cache_key(
                request_kind="ast_sweep",
                payload={"path": "rebbeca/config.py"},
                policy_hash="pol-v1",
                tool_version="0.7.0",
                source_revision="rev-aaa",
                scope_id="proj-a",
            )
            with closing(DeterministicResultCache(db, max_bytes=220, default_ttl_seconds=60, negative_ttl_seconds=10)) as cache:
                for forbidden in sorted(FORBIDDEN_CACHE_CLASSES):
                    with self.assertRaises(ValueError):
                        cache.put(
                            "bad-key",
                            {"ok": True},
                            cache_class=forbidden,
                            scope_id="proj-a",
                            source_revision="rev-aaa",
                        )

                with self.assertRaises(ValueError):
                    cache.put(
                        "too-big",
                        {"blob": "x" * 300},
                        cache_class="read_only_analysis",
                        scope_id="proj-a",
                        source_revision="rev-aaa",
                    )

                cache.put(
                    key,
                    {"loc": 100},
                    cache_class="ast_summary",
                    scope_id="proj-a",
                    source_revision="rev-aaa",
                    now=1000.0,
                )
                hit = cache.get(key, scope_id="proj-a", source_revision="rev-aaa", now=1010.0)
                self.assertTrue(hit["hit"])
                self.assertEqual(hit["value"], {"loc": 100})

                # Cross-scope and stale-revision isolation must strictly miss
                self.assertFalse(cache.get(key, scope_id="proj-b", source_revision="rev-aaa", now=1010.0)["hit"])
                self.assertFalse(cache.get(key, scope_id="proj-a", source_revision="rev-bbb", now=1010.0)["hit"])

                # Expired lookup returns expired and purges row
                expired = cache.get(key, scope_id="proj-a", source_revision="rev-aaa", now=1061.0)
                self.assertEqual(expired, {"hit": False, "reason": "expired"})

                # Bounded LRU eviction keeps bytes_used <= max_bytes
                k1 = "k1"
                k2 = "k2"
                k3 = "k3"
                cache.put(k1, {"v": "a" * 80}, cache_class="static_doc", scope_id="s1", source_revision="r1", now=2000.0)
                cache.put(k2, {"v": "b" * 80}, cache_class="static_doc", scope_id="s1", source_revision="r1", now=2001.0)
                self.assertTrue(cache.get(k1, scope_id="s1", source_revision="r1", now=2002.0)["hit"])
                res3 = cache.put(k3, {"v": "c" * 80}, cache_class="static_doc", scope_id="s1", source_revision="r1", now=2003.0)
                self.assertGreaterEqual(res3["evictions"], 1)
                self.assertFalse(cache.get(k2, scope_id="s1", source_revision="r1", now=2004.0)["hit"])
                self.assertTrue(cache.get(k1, scope_id="s1", source_revision="r1", now=2004.0)["hit"])
                st = cache.stats()
                self.assertLessEqual(st["bytes_used"], 220)
                self.assertGreaterEqual(st["evictions"], 1)
                self.assertEqual(cache.invalidate_revision("s1", "r1"), st["entries"])

    def test_incremental_symbol_index_and_focused_retrieval(self):
        with tempfile.TemporaryDirectory(prefix="rebbeca-sym-idx-") as td:
            base = Path(td)
            src = base / "repo"
            src.mkdir()
            py_file = src / "engine.py"
            py_file.write_text(
                "class Scheduler:\n"
                "    def tick(self, item):\n"
                "        return item\n\n"
                "def resolve_lease(name):\n"
                "    return name.strip()\n",
                encoding="utf-8",
            )
            cpp_file = src / "frame.cpp"
            cpp_file.write_text(
                "struct FrameStats {\n"
                "    int width;\n"
                "};\n"
                "int compute_fps(int frames) {\n"
                "    return frames * 2;\n"
                "}\n",
                encoding="utf-8",
            )
            rs_file = src / "net.rs"
            rs_file.write_text(
                "pub fn verify_packet(size: usize) -> bool {\n"
                "    size > 0\n"
                "}\n",
                encoding="utf-8",
            )
            outside = base / "outside.py"
            outside.write_text("def secret_helper():\n    return 1\n", encoding="utf-8")
            try:
                (src / "linked.py").symlink_to(outside)
            except OSError as exc:
                if os.name != "nt" or getattr(exc, "winerror", None) != 1314:
                    raise

            db = base / "code_index.sqlite3"
            with closing(IncrementalSymbolIndex(db)) as idx:
                first = idx.update_directory(src)
                self.assertEqual(first["indexed"], 3)
                self.assertEqual(first["reused"], 0)
                self.assertGreaterEqual(first["total_symbols"], 5)

                second = idx.update_directory(src)
                self.assertEqual(second["indexed"], 0)
                self.assertEqual(second["reused"], 3)

                py_file.write_text(
                    "class Scheduler:\n"
                    "    def tick(self, item):\n"
                    "        return item\n\n"
                    "def resolve_lease(name, strict=True):\n"
                    "    return name.strip()\n",
                    encoding="utf-8",
                )
                rs_file.unlink()
                third = idx.update_directory(src)
                self.assertEqual(third["indexed"], 1)
                self.assertEqual(third["reused"], 1)
                self.assertEqual(third["removed"], 1)

                ctx = idx.extract_focused_context(src, ["resolve_lease", "compute_fps"], max_chars=280, context_lines=1)
                names = [m["name"] for m in ctx["matched_symbols"]]
                self.assertTrue(len(names) >= 1)
                self.assertLessEqual(ctx["total_chars"], 280)
                self.assertNotIn("secret_helper", str(ctx))

    def test_focused_context_skips_oversized_class_and_keeps_matching_methods(self):
        with tempfile.TemporaryDirectory(prefix="rebbeca-oversized-") as td:
            base = Path(td)
            src = base / "repo"
            src.mkdir()
            padding = "\n".join(f"    # field descriptor line {i:02d} padding text for oversized class" for i in range(40))
            (src / "big.py").write_text(
                "class OversizedCache:\n"
                f"{padding}\n"
                "    def _evict_for_budget(self, used: int, cap: int) -> bool:\n"
                "        return used > cap\n",
                encoding="utf-8",
            )
            with closing(IncrementalSymbolIndex(base / "idx.sqlite3")) as idx:
                idx.update_directory(src)
                ctx = idx.extract_focused_context(src, ["OversizedCache", "_evict_for_budget"], max_chars=500, context_lines=0)
                self.assertTrue(ctx["truncated"])
                self.assertIn("_evict_for_budget", [m["name"] for m in ctx["matched_symbols"]])
                self.assertGreater(ctx["total_chars"], 0)
                self.assertLessEqual(ctx["total_chars"], 500)

                fallback = idx.extract_focused_context(src, ["OversizedCache"], max_chars=250, context_lines=0)
                self.assertTrue(fallback["truncated"])
                self.assertEqual(len(fallback["snippets"]), 1)
                self.assertGreater(fallback["total_chars"], 0)
                self.assertLessEqual(fallback["total_chars"], 250)

    def test_stable_prompt_prefix_builder_hashes_static_prefix_only(self):
        tools = [{"name": "verify", "args": ["path"]}]
        constraints = ["Preserve essential workloads", "Close SQLite connections"]
        p1 = StablePromptPrefixBuilder.build(
            system_policy="Run bounded verified patches.",
            tool_schemas=tools,
            project_constraints=constraints,
            task_packet={"objective_id": "obj-1", "allowed_files": ["a.py"]},
            focused_context="1: def alpha(): pass",
            run_timestamp="2026-12-14T12:00:00Z",
        )
        p2 = StablePromptPrefixBuilder.build(
            system_policy="Run bounded verified patches.",
            tool_schemas=tools,
            project_constraints=constraints,
            task_packet={"objective_id": "obj-2", "allowed_files": ["b.py"]},
            focused_context="1: def beta(): pass",
            run_timestamp="2026-12-14T12:05:00Z",
        )
        self.assertEqual(p1["prefix_hash"], p2["prefix_hash"])
        self.assertEqual(p1["prefix"], p2["prefix"])
        self.assertNotEqual(p1["suffix"], p2["suffix"])
        self.assertEqual(p1["prefix_chars"], len(p1["prefix"]))

        p3 = StablePromptPrefixBuilder.build(
            system_policy="Updated policy rule.",
            tool_schemas=tools,
            project_constraints=constraints,
            task_packet={"objective_id": "obj-1"},
        )
        self.assertNotEqual(p1["prefix_hash"], p3["prefix_hash"])


if __name__ == "__main__":
    unittest.main()
