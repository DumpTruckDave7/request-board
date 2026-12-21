#!/usr/bin/env python3
"""Copy recent ClerkChat text messages (all inboxes) to SharePoint
"Claude Tools/AppFolio Feed/clerkchat.json", unchanged. Read-only.
Prints only counts, never message text.
"""
import datetime
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import pull_work_orders as wo

import os
DAYS = int(os.environ.get("CC_DAYS") or 14)
OUT = os.environ.get("CC_OUT") or "clerkchat.json"


def main():
    key = wo.env("CLERKCHAT_API_KEY")
    start = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=DAYS)).isoformat(timespec="seconds").replace("+00:00", "Z")
    rows, page, total, finished, seen = [], 1, None, False, set()
    while page <= 2000:
        url = "https://web-api.clerk.chat/public/messages?" + urllib.parse.urlencode({"start": start, "limit": 50, "page": page})
        req = urllib.request.Request(url, headers={"apiKey": key, "Accept": "application/json"})
        j = None
        for attempt in range(8):
            try:
                with urllib.request.urlopen(req, timeout=wo.TIMEOUT) as r:
                    j = json.loads(r.read())
                break
            except urllib.error.HTTPError as e:
                e.read()
                if e.code == 429 and attempt < 7:
                    import time; time.sleep(5 * (attempt + 1)); continue
                sys.exit(f"ClerkChat failed: HTTP {e.code}")
        if OUT != "clerkchat.json":
            import time; time.sleep(1.2)
        if not isinstance(j, dict) or not isinstance(j.get("data"), list):
            raise ValueError("Malformed ClerkChat page")
        data = j["data"]
        fingerprint = json.dumps(data, sort_keys=True)
        if data and fingerprint in seen:
            raise ValueError("Repeated ClerkChat page")
        seen.add(fingerprint)
        total = j.get("total", total)
        rows.extend(data)
        if not data or (total is not None and len(rows) >= total):
            finished = True  # an empty page is the end; ClerkChat's total can count messages it doesn't return
            if total is not None and len(rows) < total:
                print(f"ClerkChat note: read {len(rows)} of total {total} (empty page reached)")
            break
        page += 1
    if not finished:
        raise ValueError("ClerkChat result truncated")
    print(f"ClerkChat 200, {len(rows)} messages ({page} page(s), total {total})")
    doc = {"fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "source": "ClerkChat public API, last %d days" % DAYS, "row_count": len(rows), "results": rows, "complete": True}
    content = json.dumps(doc, ensure_ascii=False).encode("utf-8")
    wo.checked_upload(doc, OUT)
    if OUT == "clerkchat.json":
        wo.write_status("clerkchat_status.json", True, fetched_at=doc["fetched_at"], row_count=len(rows), status="ok")


if __name__ == "__main__":
    try:
        main()
    except (Exception, SystemExit) as _e:
        import traceback; print('ERROR:', repr(_e)); traceback.print_exc()
        if OUT == "clerkchat.json":
            wo.write_status("clerkchat_status.json", False, status="incomplete fetch or upload")
        raise SystemExit("ClerkChat incomplete")
