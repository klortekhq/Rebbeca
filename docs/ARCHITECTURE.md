# Rebbeca Unified Architecture

KLØRTEK Rebbeca consolidates 12 zero-dependency Python 3.11+ standard-library modules into one cohesive architecture:

| Layer | Modules | Role |
| --- | --- | --- |
| **Memory & Policy Core** | `cognitive_core` | SQLite WAL + FTS5 6-type memory, `MUST`/`MUST_NOT` scope decisions, secret redaction, Tier-0 deterministic policy validator, and consistent online backups |
| **Execution & Verification** | `objectives`, `verification`, `scheduler` | `flock`-protected queue, `O_NOFOLLOW` descriptor-safe SHA-256 verification, SQLite interval scheduler |
| **Continuous Optimization** | `optimizer`, `extensions` | AST hotspot/duplicate/polling/security analyzer, SQLite `EXPLAIN QUERY PLAN` profiler, tech ROI gate, verifier-gated `OptimizationLedger`, monotonic capability narrowing |
| **Consolidation & Governance** | `identity`, `assurance`, `research`, `migration` | Component identity mapping, atomic SHA-256 assurance logs, read-only research quarantine, verified JSON/Base64-to-SQLite migration |
| **Operator Surface** | `status_page`, `status_server`, `__main__` | Zero-JS HTML5 status page, `127.0.0.1` Basic-Auth HTTP server, unified CLI |
