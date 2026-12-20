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
    rows, page, total = [], 1, None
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
        data = j.get("data") or []
        total = j.get("total", total)
        rows.extend(data)
        if not data or (total is not None and len(rows) >= total):
            break
        page += 1
    print(f"ClerkChat 200, {len(rows)} messages ({page} page(s), total {total})")
    doc = {"fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "source": "ClerkChat public API, last %d days" % DAYS, "row_count": len(rows), "results": rows}
    content = json.dumps(doc, ensure_ascii=False).encode("utf-8")
    if OUT == "clerkchat.json":
        wo.upload(json.dumps({'fetched_at': doc['fetched_at'], 'row_count': doc['row_count']}).encode(), 'clerkchat_status.json')
    print(f"SharePoint {wo.upload(content, OUT)}, saved {OUT} ({len(content)} bytes)")


if __name__ == "__main__":
    main()
