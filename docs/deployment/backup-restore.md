# Backup and Restore

Backups are local development artifacts under ignored `artifacts/backups/`. They contain a PostgreSQL custom-format dump, an upload-directory copy when present, and a manifest without credentials. Backup protection/encryption is not configured; store copies only on approved encrypted storage.

## Backup

```powershell
Set-Location D:\RuleTrace
powershell -ExecutionPolicy Bypass -File scripts\backup_phase3.ps1
```

The script uses `pg_dump --format=custom`, prompts for the `ruletrace_app` database password, copies `data/uploads`, timestamps the output, and writes a JSON manifest. It never includes a password argument or logs secrets. A backup copy should be verified before relying on it.

## Restore test

```powershell
Set-Location D:\RuleTrace
powershell -ExecutionPolicy Bypass -File scripts\restore_phase3.ps1 -BackupDirectory artifacts\backups\<timestamp>
```

Restore is restricted to `ruletrace_restore_test`. It refuses an existing target rather than overwriting it, requires confirmation, restores without owner/ACL changes, and copies files only into ignored `artifacts/restore-test/`. The normal development/production databases and `data/uploads` are not restore targets. Review the manifest and target before confirmation.