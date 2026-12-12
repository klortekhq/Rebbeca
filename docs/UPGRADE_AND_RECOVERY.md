# Upgrades, Backup & Rollback Procedures

Take and verify a snapshot before upgrading.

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

3. **Offline rollback:**
   Stop the status server and any workers or other processes that use the database. If SQLite left a WAL or journal after an interrupted shutdown, let SQLite recover and close the database before restoring.
   ```sh
   python3 -m rebbeca rollback-snapshot /path/to/backups/upgrade-0.7.0-<timestamp>
   ```
   Re-verifies checksums and SQLite integrity, then replaces each restored file. Restart the service after the command succeeds.
