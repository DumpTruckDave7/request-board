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


def get(url, token):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token})
    try:
        with urllib.request.urlopen(req, timeout=wo.TIMEOUT) as r:
            return 200, json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            code = json.loads(e.read()).get("error", {}).get("code", "")
        except Exception:
            code = ""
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
    chats = []
    while url:
        s, page = get(url, token)
        if s != 200:
            status = f"chats {s} {page.get('_err', '')}"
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
        pages = 0
        while murl and pages < 6:
            s, page = get(murl, token)
            pages += 1
            if s != 200:
                status = f"messages {s} {page.get('_err', '')}"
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
            murl = None if stop else page.get("@odata.nextLink")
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
        status, chats, msgs = pull_user(u, token, now, since_s)
        who = u.split("@")[0].lower()
        people[who] = {"ok": status == "ok", "status": status, "chats": chats, "messages": len(msgs)}
        print(f"Teams chats {who}: {status}, {chats} chats, {len(msgs)} messages")
        if status == "ok":
            any_ok = True
            name = "teams_cloud.json" if who == "david.tyree" else f"teams_cloud_{who}.json"
            wo.upload(json.dumps({"fetched_at": now.isoformat(timespec="seconds"), "since": since_s, "user": u,
                                  "source": "cloud", "messages": msgs}).encode(), "Private/Teams/" + name)
    tot = sum(p["messages"] for p in people.values())
    wo.upload(json.dumps({"fetched_at": now.isoformat(timespec="seconds"), "ok": any_ok and all(p["ok"] for p in people.values()),
                          "status": "ok" if any_ok else next(iter(people.values()))["status"],
                          "chats": sum(p["chats"] for p in people.values()), "messages": tot, "people": people}).encode(),
              "teams_status.json")


if __name__ == "__main__":
    main()
