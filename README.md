# motobas-db-backup

Nightly encrypted backup of the Motobas production database (Neon project `motobas`, region AWS Europe Frankfurt, branch `production`), plus a daily Neon snapshot branch. Everything runs on free tiers. No dump ever lands in this repository or in a workflow log: the encrypted dump goes to a private object-storage bucket and the job logs only sizes, hashes and object keys.

## What runs

`.github/workflows/backup.yml`, nightly at **01:23 UTC (03:23 Cairo)** and on demand (`workflow_dispatch`).

1. **dump job** - installs the PostgreSQL 18 client, runs `pg_dump -Fc` against the production database over TLS, encrypts the dump with AES-256-CBC (PBKDF2, 200k iterations, random salt), uploads it to the private Neon object-storage bucket `db-backups` under `daily/motobas-<UTC timestamp>.dump.enc`, then deletes objects older than **35 days**.
2. **snapshot job** - creates a Neon branch `backup/YYYY-MM-DD`, a copy-on-write clone of production that Neon deletes automatically after 8 days. This is the fast recovery path: no dump, no restore, full fidelity.

## Where the copies live

- Object storage: `s3://db-backups/daily/...` on the project's Neon object-storage endpoint (S3-compatible, path addressing; the endpoint URL is in the `NEON_S3_ENDPOINT` repo secret). The bucket is **private** - a credential is required to read.
- Snapshot branches: Neon project `motobas` (`snowy-grass-82267603`), branches named `backup/...`.
- Neon's own instant restore: history window on the Free plan is 6 hours (Settings -> Postgres).

## Secrets this repo needs

| Secret | What it is |
| --- | --- |
| `NEON_DATABASE_URL` | direct (unpooled) connection string for the production database |
| `BACKUP_PASSPHRASE` | passphrase the dump is encrypted with - without it the dumps cannot be opened |
| `NEON_S3_ACCESS_KEY_ID` / `NEON_S3_SECRET_ACCESS_KEY` | Neon object-storage credential (scopes `storage:read`, `storage:write`) |
| `NEON_S3_ENDPOINT` / `NEON_S3_REGION` | the branch's object-storage endpoint URL and its region (`eu-central-1`) |
| `NEON_API_KEY` / `NEON_PROJECT_ID` / `NEON_BRANCH_ID` | only for the snapshot-branch job |

## Restore

Restore into a **fresh, empty** database (a new Neon project, or a new branch with the schema dropped). Never restore over production.

```bash
export BACKUP_PASSPHRASE='...'            # the passphrase from the repo secret
export AWS_ACCESS_KEY_ID='...' AWS_SECRET_ACCESS_KEY='...'
export NEON_S3_ENDPOINT='<endpoint from the NEON_S3_ENDPOINT secret>'
export NEON_S3_REGION='eu-central-1'
pip install boto3

# 1. list what is available
python3 - <<'PY'
import os, boto3
s3 = boto3.client("s3", endpoint_url=os.environ["NEON_S3_ENDPOINT"], region_name=os.environ["NEON_S3_REGION"])
for o in s3.list_objects_v2(Bucket="db-backups", Prefix="daily/").get("Contents", []):
    print(o["LastModified"].isoformat(), o["Size"], o["Key"])
PY

# 2. restore (downloads, decrypts, pg_restore into the target)
./scripts/restore.sh daily/motobas-20261210T111343Z.dump.enc 'postgresql://...target...'
```

Then check the data:

```sql
select count(*) from bookings;            -- expect 30 at 2026-12-10
select count(*) from directory_listings;  -- expect 119
select * from bookings where public_reference = 'MTB-C9A807A2F0';
```

Fast path instead of a dump restore: in the Neon console open the `backup/YYYY-MM-DD` branch and use **Restore** on `production`, or point the app at that branch.

## Verified

2026-12-10: dump of production (336 KB encrypted), uploaded, downloaded again, decrypted, restored into a brand-new isolated Neon project. All 46 tables came back; row counts matched production (bookings 30, organizations 3, branches 3, directory_listings 119, medical_services 40, analytics_events 1266, audit_logs 1246, _prisma_migrations 23); booking `MTB-C9A807A2F0` read back with the same patient snapshot; the md5 of the sorted booking id set matched production. Clean restore into an empty database took about 54 seconds.

## Cost

Free. Neon Free plan: 1 GB Postgres storage per project, 5 GB object storage per project, 100 CU-hours per project. GitHub Actions on a private repo: 2,000 free minutes a month; this workflow uses about 60.
