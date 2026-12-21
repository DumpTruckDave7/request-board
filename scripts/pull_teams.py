#!/usr/bin/env python3
"""Every staff member's Teams chat messages for the last 14 days, from Microsoft Graph (app-only, Chat.Read.All),
one file per person in SharePoint "Claude Tools/AppFolio Feed/Private/Teams/" (teams_cloud.json for David,
the folder the old basement reader used, and teams_cloud_<first.last>.json for everyone else), plus teams_status.json.

Read-only. Prints only counts, never message text or names.
"""
import datetime
import html
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import pull_work_orders as wo

import os
STAFF = [x.strip() for x in os.environ.get("TEAMS_USERS", ",".join([
    "David.Tyree@propertieswithparagon.com", "Eric.Bonick@propertieswithparagon.com",
    "Matthew.Nelson@propertieswithparagon.com", "Brian.Fidler@propertieswithparagon.com",
    "Biquiana.Rivas@propertieswithparagon.com", "Matthew.Asher@propertieswithparagon.com",
])).split(",") if x.strip()]
DAYS = 14


def get(url, token, tries=4):
    import time
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
        try:
            with urllib.request.urlopen(req, timeout=wo.TIMEOUT) as r:
                return 200, json.loads(r.read())
        except urllib.error.HTTPError as e:
            try:
                code = json.loads(e.read()).get("error", {}).get("code", "")
            except Exception:
                code = ""
            if e.code in (429, 503, 504) and attempt < tries - 1:
                wait = e.headers.get("Retry-After") if e.headers else None
                time.sleep(min(int(wait) if wait and wait.isdigit() else 10 * (attempt + 1), 60))
                continue
            return e.code, {"_err": code}


def text(body):
    s = (body or {}).get("content") or ""
    if (body or {}).get("contentType") == "html":
        s = re.sub(r"<br\s*/?>|</p>|</div>", "\n", s, flags=re.I)
        s = re.sub(r"<[^>]+>", "", s)
    return html.unescape(s).strip()


def pull_user(USER, token, now, since_s):
    status, msgs, chats_seen = "ok", [], 0
    url = (f"https://graph.microsoft.com/v1.0/users/{urllib.parse.quote(USER)}/chats"
           f"?$expand=members&$top=50")
    chats, seen = [], set()
    while url:
        if url in seen or len(seen) >= 500 or not url.startswith("https://graph.microsoft.com/"):
            return "chat pagination incomplete", 0, []
        seen.add(url)
        s, page = get(url, token)
        if s != 200 or not isinstance(page, dict) or not isinstance(page.get("value"), list):
            status = f"chats {s} {(page or {}).get('_err', '')}"
            break
        chats += page.get("value", [])
        url = page.get("@odata.nextLink")
    for c in chats:
        upd = c.get("lastUpdatedDateTime") or ""
        if upd and upd < since_s:
            continue
        chats_seen += 1
        members = [m.get("displayName") for m in c.get("members") or [] if m.get("displayName")]
        murl = f"https://graph.microsoft.com/v1.0/chats/{c['id']}/messages?$top=50"
        pages, seen_msgs = 0, set()
        while murl:
            if pages >= 500 or murl in seen_msgs or not murl.startswith("https://graph.microsoft.com/"):
                status = "message pagination incomplete"; break
            seen_msgs.add(murl)
            s, page = get(murl, token)
            pages += 1
            if s == 403:
                # A chat the app isn't allowed to read (David said to ignore it). Skip just this chat.
                print(f"  skipped one chat: 403 Forbidden")
                break
            if s != 200 or not isinstance(page, dict) or not isinstance(page.get("value"), list):
                status = f"messages {s} {(page or {}).get('_err', '')}"
                break
            stop = False
            for m in page.get("value", []):
                at = m.get("createdDateTime") or ""
                if at < since_s:
                    stop = True
                    continue
                if m.get("messageType") != "message":
                    continue
                t = text(m.get("body"))
                if not t and not m.get("attachments"):
                    continue
                frm = ((m.get("from") or {}).get("user") or {}).get("displayName") or ""
                msgs.append({"id": m.get("id"), "chat_id": c["id"], "chat_topic": c.get("topic") or "",
                             "chat_type": c.get("chatType"), "at": at, "from": frm,
                             "to_or_members": members, "text": t,
                             "attachments": [a.get("name") for a in m.get("attachments") or [] if a.get("name")],
                             "mentions_david": any("David" in ((x.get("mentioned") or {}).get("user") or {}).get("displayName", "")
                                                   for x in m.get("mentions") or [])})
            murl = page.get("@odata.nextLink")
        if status != "ok":
            break
    msgs.sort(key=lambda x: x["at"], reverse=True)
    return status, chats_seen, msgs


def main():
    token = wo.graph_token()
    now = datetime.datetime.now(datetime.timezone.utc)
    since_s = (now - datetime.timedelta(days=DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    people, any_ok = {}, False
    for u in STAFF:
        try:
            status, chats, msgs = pull_user(u, token, now, since_s)
        except (Exception, SystemExit) as _e:
            import traceback; print('ERROR:', repr(_e)); traceback.print_exc()
            status, chats, msgs = "read failed", 0, []
        who = u.split("@")[0].lower()
        people[who] = {"ok": status == "ok", "complete": status == "ok", "status": status, "chats": chats, "messages": len(msgs)}
        print(f"Teams chats {who}: {status}, {chats} chats, {len(msgs)} messages")
        if status == "ok":
            name = "teams_cloud.json" if who == "david.tyree" else f"teams_cloud_{who}.json"
            try:
                wo.checked_upload({"fetched_at": now.isoformat(timespec="seconds"), "since": since_s, "user": u,
                                   "source": "cloud", "messages": msgs, "complete": True}, "Private/Teams/" + name)
                any_ok = True
                people[who]["fetched_at"] = now.isoformat(timespec="seconds")
            except (Exception, SystemExit) as _e:
                import traceback; print('ERROR:', repr(_e)); traceback.print_exc()
                people[who].update(ok=False, complete=False, status="upload failed")
    tot = sum(p["messages"] for p in people.values())
    complete = bool(people) and all(p["ok"] for p in people.values())
    wo.write_status("teams_status.json", complete, fetched_at=now.isoformat(timespec="seconds"),
                    status="ok" if complete else "partial" if any_ok else "failed",
                    chats=sum(p["chats"] for p in people.values()), messages=tot, people=people)
    if not complete:
        raise SystemExit("Teams fetch/upload incomplete")


if __name__ == "__main__":
    main()
