#!/usr/bin/env python3
"""Keep a growing history of ClerkChat texts (all inboxes) in SharePoint
"Claude Tools/AppFolio Feed/clerkchat_history.json". Read-only on ClerkChat.
Each run pulls the last CC_DAYS days slowly, merges them into the saved
history by message id, and saves it back. Never deletes a message.
Saves progress every 100 pages so a long backfill keeps what it got.
Prints only counts, never message text.
"""
import datetime
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import pull_work_orders as wo

DAYS = int(os.environ.get("CC_DAYS") or 3)
OUT = "clerkchat_history.json"
PAUSE = float(os.environ.get("CC_PAUSE") or 2.0)


def load():
    base = f"https://graph.microsoft.com/v1.0/drives/{wo.DRIVE_ID}/items/{wo.FOLDER_ID}:/{OUT}:/content"
    req = urllib.request.Request(base, headers={"Authorization": "Bearer " + wo.graph_token()})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        e.read()
        if e.code == 404:
            return {"results": []}
        sys.exit(f"SharePoint read failed: HTTP {e.code}")


def key(m):
    k = m.get("id") or m.get("_id") or m.get("messageId")
    if k:
        return str(k)
    return hashlib.sha1(json.dumps(m, sort_keys=True).encode()).hexdigest()


def when(m):
    return str(m.get("created") or m.get("createdAt") or m.get("created_at") or m.get("date") or m.get("sentAt") or "")


def save(store, note, complete=False):
    rows = sorted(store.values(), key=when)
    doc = {"fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "source": "ClerkChat public API, merged history", "note": note, "complete": complete,
           "oldest": when(rows[0]) if rows else "", "newest": when(rows[-1]) if rows else "",
           "row_count": len(rows), "results": rows}
    content = json.dumps(doc, ensure_ascii=False).encode("utf-8")
    filename = OUT if complete else "clerkchat_history_partial.json"
    wo.checked_upload(doc, filename)
    wo.write_status("clerkchat_history_status.json", complete, fetched_at=doc["fetched_at"], row_count=len(rows), status=note)
    print(f"Saved {filename}: {len(rows)} messages")


def main():
    api = wo.env("CLERKCHAT_API_KEY")
    store = {key(m): m for m in (load().get("results") or [])}
    before = len(store)
    print(f"History had {before} messages")
    start = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=DAYS)).isoformat(timespec="seconds").replace("+00:00", "Z")
    page, total, got, finished, seen = 1, None, 0, False, set()
    while page <= 5000:
        url = "https://web-api.clerk.chat/public/messages?" + urllib.parse.urlencode({"start": start, "limit": 50, "page": page})
        req = urllib.request.Request(url, headers={"apiKey": api, "Accept": "application/json"})
        j = None
        for attempt in range(10):
            try:
                with urllib.request.urlopen(req, timeout=wo.TIMEOUT) as r:
                    j = json.loads(r.read())
                break
            except urllib.error.HTTPError as e:
                e.read()
                if e.code == 429 and attempt < 9:
                    time.sleep(15 * (attempt + 1))
                    continue
                save(store, f"stopped at page {page}: HTTP {e.code}")
                sys.exit(f"ClerkChat failed: HTTP {e.code}")
        if not isinstance(j, dict) or not isinstance(j.get("data"), list):
            raise ValueError("Malformed ClerkChat page")
        data = j["data"]
        fp = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        if data and fp in seen:
            raise ValueError("Repeated ClerkChat page")
        seen.add(fp)
        total = j.get("total", total)
        if os.environ.get("CC_PROBE"):
            ds = sorted(when(m) for m in data)
            print(f"page {page}: {len(data)} rows, total {total}, top keys {sorted(j.keys())}, row keys {sorted(data[0].keys()) if data else []}, dates {ds[:1]}..{ds[-1:]}")
        for m in data:
            store[key(m)] = m
        got += len(data)
        if not data or (total is not None and got >= total):
            finished = total is None or got >= total
            break
        if page % 100 == 0:
            save(store, f"checkpoint at page {page} of about {((total or 0) + 49) // 50}")
        page += 1
        time.sleep(PAUSE)
    if not finished:
        save(store, "page cap reached; incomplete")
        raise SystemExit("History pull truncated")
    save(store, f"pulled {got} from the last {DAYS} days, {len(store) - before} new", complete=True)


if __name__ == "__main__":
    main()
