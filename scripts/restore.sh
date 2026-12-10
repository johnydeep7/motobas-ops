#!/usr/bin/env bash
# Restore a Motobas backup into a target database.
#   usage: BACKUP_PASSPHRASE=... AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=... \
#          NEON_S3_ENDPOINT=... NEON_S3_REGION=... \
#          ./scripts/restore.sh <object-key> <target-database-url>
# <object-key> looks like daily/motobas-20261210T111343Z.dump.enc
set -euo pipefail
KEY=${1:?object key required}
TARGET=${2:?target database url required}
BUCKET=${BUCKET:-db-backups}
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
python3 - "$KEY" "$WORK/backup.dump.enc" <<'PY'
import os, sys, boto3
key, out = sys.argv[1], sys.argv[2]
s3 = boto3.client("s3", endpoint_url=os.environ["NEON_S3_ENDPOINT"], region_name=os.environ["NEON_S3_REGION"],
                  aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"])
s3.download_file(os.environ.get("BUCKET", "db-backups"), key, out)
print("downloaded", key, os.path.getsize(out), "bytes")
PY
openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in "$WORK/backup.dump.enc" -out "$WORK/backup.dump" -pass env:BACKUP_PASSPHRASE
pg_restore -d "$TARGET" --no-owner --no-privileges "$WORK/backup.dump"
echo "restore finished"
