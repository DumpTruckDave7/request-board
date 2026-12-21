#!/usr/bin/env python3
"""Pull AppFolio work orders and save them to SharePoint, unchanged.

Run by .github/workflows/appfolio-work-orders.yml. Reads its keys from
environment variables (GitHub repository secrets). This repo is public, and so
are its Actions logs: this script prints only status codes and counts, never
any row, name, address or error body.

Output file (SharePoint: Claude Tools/AppFolio Feed/work_orders.json):
  {"fetched_at", "source", "filters", "status", "row_count", "results": [...]}
"results" is exactly what the AppFolio Reports API returned, pages joined.
"""
import base64
import hashlib
import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# Which work orders to ask for. AppFolio's work_order report codes:
#   0 New, 1 Estimate Requested, 2 Estimated, 3 Scheduled, 6 Waiting,
#   8 Work Done, 9 Assigned, 12 Ready to Bill (all open)
#   4 Completed, 5 Canceled, 7 Completed No Need To Bill (closed, left out)
# Without this filter AppFolio leaves out Waiting, Work Done and Ready to Bill.
# "status_date": "all" turns off the report's default date window (created on
# or after the 1st of the month three months back), which hid older open WOs.
FILTERS = {
    "work_order_statuses": ["0", "1", "2", "3", "6", "8", "9", "12"],
    "status_date": "all",
}

# SharePoint folder "Claude Tools/AppFolio Feed" (ParagonManagement2 Documents).
# The app may write only inside this folder (Files.SelectedOperations.Selected).
DRIVE_ID = "b!cGFK7_JMWECvUim37IT9zgm5uYxU1CNErGeXsHDeSYRPKPle1wg4Q7BOXL1_2MCg"
FOLDER_ID = "013WI5YMMFVH7A2JQZVRGZNADYDEKZYQDW"
FILE_NAME = "work_orders.json"

SIMPLE_UPLOAD_MAX = 3_500_000  # Graph's simple upload takes up to 4 MB
CHUNK = 320 * 1024 * 16        # upload-session chunks must be multiples of 320 KiB
TIMEOUT = 60


def env(name):
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"Missing secret {name}")
    return value


def retry_wait(e, attempt):
    """AppFolio says 429 when two jobs ask at once. Honor Retry-After, else wait 15, 30, 60 seconds."""
    try:
        return min(120, max(1, int(e.headers.get("Retry-After", ""))))
    except (TypeError, ValueError):
        return 15 * (2 ** attempt)


def call(req, what):
    """Send a request; return (status, body bytes). Never prints the body."""
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            e.read()
            if e.code in (429, 502, 503, 504) and attempt < 3:
                wait = retry_wait(e, attempt)
                print(f"{what}: HTTP {e.code}, waiting {wait}s and trying again")
                time.sleep(wait)
                continue
            sys.exit(f"{what} failed: HTTP {e.code}")
        except urllib.error.URLError as e:
            sys.exit(f"{what} failed: could not connect ({type(e.reason).__name__})")


def appfolio_rows():
    db = env("APPFOLIO_DB")
    url = f"https://{db}.appfolio.com/api/v2/reports/work_order.json"
    basic = base64.b64encode(
        f"{env('APPFOLIO_CLIENT_ID')}:{env('APPFOLIO_CLIENT_SECRET')}".encode()
    ).decode()
    headers = {"Authorization": "Basic " + basic, "Content-Type": "application/json",
               "Accept": "application/json"}

    body = json.dumps(FILTERS).encode()
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    status, raw = call(req, "AppFolio report")
    first_status = status
    page = json.loads(raw)
    if not isinstance(page.get("results"), list):
        raise ValueError("missing report results")
    rows = list(page["results"])
    seen = set()
    pages = 1
    while page.get("next_page_url"):
        nxt = page["next_page_url"]
        if nxt in seen or pages >= 200:
            raise ValueError("pagination repeated or capped")
        seen.add(nxt)
        if not nxt.startswith(f"https://{db}.appfolio.com/"):
            sys.exit("AppFolio next page pointed to another host; stopped")
        req = urllib.request.Request(nxt, headers=headers, method="GET")
        status, raw = call(req, f"AppFolio report page {pages + 1}")
        page = json.loads(raw)
        if not isinstance(page.get("results"), list):
            raise ValueError("missing report page results")
        rows.extend(page["results"])
        pages += 1
        if pages > 200:
            sys.exit("AppFolio report returned over 200 pages; stopped")
    return first_status, rows, pages


def graph_token():
    tenant = env("MS_TENANT_ID")
    data = urllib.parse.urlencode({
        "client_id": env("MS_CLIENT_ID"),
        "client_secret": env("MS_CLIENT_SECRET"),
        "scope": "https://graph.microsoft.com/.default",
        "grant_type": "client_credentials",
    }).encode()
    req = urllib.request.Request(
        f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",
        data=data, method="POST")
    _, raw = call(req, "Microsoft sign-in")
    return json.loads(raw)["access_token"]


def upload(content, file_name=FILE_NAME):
    token = graph_token()
    base = (f"https://graph.microsoft.com/v1.0/drives/{DRIVE_ID}"
            f"/items/{FOLDER_ID}:/{file_name}:")
    auth = {"Authorization": "Bearer " + token}
    if len(content) <= SIMPLE_UPLOAD_MAX:
        req = urllib.request.Request(
            base + "/content", data=content, method="PUT",
            headers={**auth, "Content-Type": "application/json"})
        status, _ = call(req, "SharePoint upload")
        return status
    req = urllib.request.Request(
        base + "/createUploadSession", method="POST",
        data=json.dumps({"item": {"@microsoft.graph.conflictBehavior": "replace"}}).encode(),
        headers={**auth, "Content-Type": "application/json"})
    _, raw = call(req, "SharePoint upload session")
    session = json.loads(raw)["uploadUrl"]
    total, status = len(content), 0
    for start in range(0, total, CHUNK):
        part = content[start:start + CHUNK]
        end = start + len(part) - 1
        req = urllib.request.Request(
            session, data=part, method="PUT",
            headers={"Content-Length": str(len(part)),
                     "Content-Range": f"bytes {start}-{end}/{total}"})
        status, _ = call(req, "SharePoint upload chunk")
    if status not in (200, 201):
        raise RuntimeError("upload session did not finish")
    return status


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def checked_upload(doc, filename):
    content = json.dumps(doc, ensure_ascii=False).encode("utf-8")
    status = upload(content, filename)
    if status not in (200, 201):
        raise RuntimeError("SharePoint upload not confirmed")
    return status


def write_status(filename, complete, **details):
    # Never give a failed attempt a fresh data timestamp.
    doc = {"attempted_at": utc_now(), "ok": bool(complete), "complete": bool(complete), **details}
    if not complete:
        doc.pop("fetched_at", None)
    return checked_upload(doc, filename)


def main():
    status, rows, pages = appfolio_rows()
    print(f"AppFolio {status}, {len(rows)} rows, {pages} page(s)")
    doc = {
        "fetched_at": datetime.datetime.now(datetime.timezone.utc)
        .isoformat(timespec="seconds"),
        "source": "AppFolio Reports API v2, work_order report",
        "filters": FILTERS,
        "status": status,
        "complete": True,
        "row_count": len(rows),
        "results": rows,
    }
    content = json.dumps(doc, ensure_ascii=False).encode("utf-8")
    up = checked_upload(doc, FILE_NAME)
    print(f"SharePoint {up}, saved {FILE_NAME} ({len(content)} bytes)")
    ids = [{"sr": r.get("service_request_id"), "wo": r.get("work_order_id"),
            "number": r.get("work_order_number"), "status": r.get("status"),
            # fingerprint of every field in the report row: changes when anything AppFolio reports changes
            "fp": hashlib.sha1(json.dumps(r, sort_keys=True, default=str).encode()).hexdigest()[:12]}
           for r in rows]
    small = json.dumps({"fetched_at": doc["fetched_at"], "work_orders": ids}).encode()
    checked_upload(json.loads(small), "wo_ids.json")
    write_status("work_orders_status.json", True, fetched_at=doc["fetched_at"], row_count=len(rows), pages=pages, status="ok")


if __name__ == "__main__":
    try:
        main()
    except (Exception, SystemExit) as _e:
        import traceback; print('ERROR:', repr(_e)); traceback.print_exc()
        write_status("work_orders_status.json", False, status="incomplete fetch or upload")
        raise SystemExit("Work order feed failed; previous complete data retained where no commit occurred")
