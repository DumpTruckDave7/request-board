#!/usr/bin/env python3
"""Read Column (read-only) and save it to SharePoint, unchanged.

Run by .github/workflows/column.yml. COLUMN_API_KEY is a View Only key, sent
with HTTP Basic auth and a blank username. This script only makes GET
requests. This repo and its Actions logs are public: it prints only status
codes and counts, never an account, name, amount or error body.

Output file (SharePoint: Claude Tools/AppFolio Feed/column.json):
  {"fetched_at", "source", "since", "counts",
   "bank_accounts": [...],                       # every account, with balances
   "transfers": {"checks": [...], "ach": [...], ...}}   # created in the last 30 days
Each list is exactly what Column returned, pages joined. A transfer's status
and its timeline (initiated_at, settled_at, deposited_at, returned_at, ...)
are fields on the transfer itself.
"""
import base64
import datetime
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

from pull_work_orders import env, checked_upload, write_status

BASE = "https://api.column.com"
FILE_NAME = "column.json"
DAYS = 30
PAGE = 100
MAX_PAGES = 200
TIMEOUT = 60

# Transfer types to read, by Column endpoint. "checks" holds check deposits
# and issued checks.
TRANSFER_TYPES = ["checks", "ach", "wire", "book", "realtime", "international-wire"]


def get(path, params, auth):
    url = f"{BASE}/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, method="GET",
                                 headers={"Authorization": auth, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        e.read()
        sys.exit(f"Column {path} failed: HTTP {e.code}")
    except urllib.error.URLError as e:
        sys.exit(f"Column {path} failed: could not connect ({type(e.reason).__name__})")


def list_all(path, params, auth):
    """Follow has_more / starting_after until every page is read."""
    rows, after, pages, status, seen = [], None, 0, 0, set()
    while True:
        p = dict(params, limit=PAGE)
        if after:
            p["starting_after"] = after
        status, page = get(path, p, auth)
        lists = [v for v in page.values() if isinstance(v, list) and (not v or isinstance(v[0], dict))]
        if not lists:
            raise ValueError("Malformed Column page (no list in reply)")
        items = max(lists, key=len)
        rows.extend(items)
        pages += 1
        if not page.get("has_more") or not items:
            return status, rows
        if not items or not items[-1].get("id") or items[-1]["id"] in seen:
            raise ValueError("Incomplete Column pagination")
        if pages >= MAX_PAGES:
            sys.exit(f"Column {path} returned over {MAX_PAGES} pages; stopped")
        after = items[-1]["id"]
        seen.add(after)


def main():
    auth = "Basic " + base64.b64encode(f":{env('COLUMN_API_KEY')}".encode()).decode()
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    since = (now - datetime.timedelta(days=DAYS)).isoformat().replace("+00:00", "Z")

    status, accounts = list_all("bank-accounts", {}, auth)
    print(f"Column bank-accounts {status}, {len(accounts)} accounts")
    transfers, counts = {}, {"bank_accounts": len(accounts)}
    for t in TRANSFER_TYPES:
        status, rows = list_all(f"transfers/{t}", {"created.gte": since}, auth)
        transfers[t] = rows
        counts[t] = len(rows)
        print(f"Column transfers/{t} {status}, {len(rows)} transfers")

    doc = {
        "fetched_at": now.isoformat(),
        "source": "Column API, read-only key",
        "complete": True,
        "since": since,
        "counts": counts,
        "bank_accounts": accounts,
        "transfers": transfers,
    }
    content = json.dumps(doc, ensure_ascii=False).encode("utf-8")
    up = checked_upload(doc, FILE_NAME)
    write_status("column_status.json", True, fetched_at=doc["fetched_at"], status="ok", counts=counts)
    print(f"SharePoint {up}, saved {FILE_NAME} ({len(content)} bytes)")


if __name__ == "__main__":
    try:
        main()
    except (Exception, SystemExit) as _e:
        import traceback; print('ERROR:', repr(_e)); traceback.print_exc()
        write_status("column_status.json", False, status="incomplete fetch or upload")
        raise SystemExit("Column feed incomplete")
