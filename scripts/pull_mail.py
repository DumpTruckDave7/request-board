#!/usr/bin/env python3
"""Copy recent Outlook mail (David's mailbox plus Billing, Info and Accounting)
to SharePoint "Claude Tools/AppFolio Feed/mail.json", unchanged.

Read-only. Exchange limits this app to those four mailboxes (RBAC for
Applications, "PM Board Mail Feed" scope). Prints only counts, never mail.
"""
import datetime
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import pull_work_orders as wo

MAILBOXES = ["David.Tyree@propertieswithparagon.com", "Billing@propertieswithparagon.com",
             "Info@propertieswithparagon.com", "Accounting@propertieswithparagon.com"]
FOLDERS = ["inbox", "sentitems"]
DAYS = 14
FIELDS = ("id,conversationId,subject,from,toRecipients,ccRecipients,receivedDateTime,"
          "sentDateTime,bodyPreview,isRead,flag,hasAttachments,webLink,importance")


def get(url, token):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token,
                                               "Prefer": 'outlook.body-content-type="text"'})
    try:
        with urllib.request.urlopen(req, timeout=wo.TIMEOUT) as r:
            return 200, json.loads(r.read())
    except urllib.error.HTTPError as e:
        e.read()
        return e.code, None


def main():
    token = wo.graph_token()
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out, counts, coverage = [], {}, {}
    for mb in MAILBOXES:
        for f in FOLDERS:
            field = "sentDateTime" if f == "sentitems" else "receivedDateTime"
            q = urllib.parse.urlencode({"$select": FIELDS, "$top": "100",
                                        "$filter": f"{field} ge {since}", "$orderby": f"{field} desc"})
            url = f"https://graph.microsoft.com/v1.0/users/{urllib.parse.quote(mb)}/mailFolders/{f}/messages?{q}"
            n, pages, seen, error = 0, 0, set(), ""
            while url:
                if pages >= 200 or url in seen or not url.startswith("https://graph.microsoft.com/"):
                    error = "pagination incomplete"; break
                seen.add(url)
                try:
                    status, page = get(url, token)
                except Exception:
                    status, page = "connection failed", None
                if status != 200 or not isinstance(page, dict) or not isinstance(page.get("value"), list):
                    error = f"Graph {status} or invalid response"; break
                for m in page["value"]:
                    m["mailbox"], m["folder"] = mb, f
                    out.append(m)
                    n += 1
                url = page.get("@odata.nextLink")
                pages += 1
            counts[f"{mb.split('@')[0]}/{f}"] = n
            coverage[f"{mb.split('@')[0]}/{f}"] = {"complete": not error, "pages": pages, "rows": n, "status": error or "ok"}
            print(f"{mb.split('@')[0]} {f}: {n} messages")
    doc = {"fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "source": "Microsoft Graph, read-only, last %d days" % DAYS, "counts": counts,
           "row_count": len(out), "results": out, "complete": all(v["complete"] for v in coverage.values()), "coverage": coverage}
    if not doc["complete"]:
        wo.write_status("mail_status.json", False, coverage=coverage, status="partial; last complete retained")
        raise SystemExit("Mail fetch incomplete")
    try:
        wo.checked_upload(doc, "Private/mail.json")
    except (Exception, SystemExit) as _e:
        import traceback; print('ERROR:', repr(_e)); traceback.print_exc()
        wo.write_status("mail_status.json", False, coverage=coverage, status="upload failed")
        raise SystemExit("Mail upload failed")
    wo.write_status("mail_status.json", True, fetched_at=doc["fetched_at"], row_count=len(out), coverage=coverage, status="ok")


if __name__ == "__main__":
    main()
