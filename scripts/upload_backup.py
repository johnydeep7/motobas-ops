#!/usr/bin/env python3
"""Upload an encrypted dump to the private Neon object-storage bucket and prune old dumps."""
import os, sys
from datetime import datetime, timedelta, timezone
import boto3

def main() -> int:
    path, key = sys.argv[1], sys.argv[2]
    bucket = os.environ.get("BUCKET", "db-backups")
    retention_days = int(os.environ.get("RETENTION_DAYS", "35"))
    s3 = boto3.client(
        "s3",
        endpoint_url=os.environ["NEON_S3_ENDPOINT"],
        region_name=os.environ["NEON_S3_REGION"],
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
    )
    s3.upload_file(path, bucket, key, ExtraArgs={"Metadata": {
        "format": "pg_dump-custom",
        "cipher": "aes-256-cbc-pbkdf2-200000",
        "sha256": os.environ.get("DUMP_SHA256", ""),
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }})
    print(f"uploaded s3://{bucket}/{key} ({os.path.getsize(path)} bytes)")

    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    pruned = 0
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix="daily/"):
        for obj in page.get("Contents", []):
            if obj["LastModified"] < cutoff:
                s3.delete_object(Bucket=bucket, Key=obj["Key"])
                pruned += 1
    print(f"pruned {pruned} object(s) older than {retention_days} days")
    return 0

if __name__ == "__main__":
    sys.exit(main())
