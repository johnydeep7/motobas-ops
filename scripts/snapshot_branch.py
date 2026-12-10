#!/usr/bin/env python3
"""Create today's Neon snapshot branch (a copy-on-write clone of production, kept 8 days)."""
import json, os, urllib.request
from datetime import datetime, timedelta, timezone

API = "https://console.neon.tech/api/v2"
key = os.environ["NEON_API_KEY"]
project = os.environ["NEON_PROJECT_ID"]
parent = os.environ["NEON_BRANCH_ID"]

name = "backup/" + datetime.now(timezone.utc).strftime("%Y-%m-%d")
expires = (datetime.now(timezone.utc) + timedelta(days=8)).strftime("%Y-%m-%dT%H:%M:%SZ")
body = json.dumps({"branch": {"parent_id": parent, "name": name, "expires_at": expires}}).encode()
req = urllib.request.Request(
    f"{API}/projects/{project}/branches", data=body, method="POST",
    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
)
try:
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.load(r)
    b = data.get("branch", {})
    print(f"snapshot branch created: {b.get('name')} ({b.get('id')}) expires {b.get('expires_at')}")
except urllib.error.HTTPError as e:
    msg = e.read().decode(errors="replace")
    if "already exists" in msg:
        print("snapshot branch for today already exists, nothing to do")
    else:
        raise SystemExit(f"snapshot failed: HTTP {e.code} {msg}")
