# Upgrades, Backup & Rollback Procedures

Rebbeca guarantees recoverable upgrades without risking live state corruption:

1. **Snapshot before upgrade:**
   ```sh
   python3 -m rebbeca upgrade-snapshot --version 0.7.0
   ```
   Creates an online consistent SQLite backup (`sqlite3.Connection.backup`) plus configuration copy and SHA-256 `manifest.json` inside `backups_dir`.

2. **Verify backup integrity without touching live DBs:**
   ```sh
   python3 -m rebbeca verify-snapshot /path/to/backups/upgrade-0.7.0-<timestamp>
   ```
   Checks every artifact SHA-256 digest and runs `PRAGMA integrity_check`.

3. **Atomic rollback:**
   ```sh
   python3 -m rebbeca rollback-snapshot /path/to/backups/upgrade-0.7.0-<timestamp>
   ```
   Re-verifies checksums and SQLite integrity first, then restores atomically.
