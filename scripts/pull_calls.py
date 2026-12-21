#!/usr/bin/env python3
"""Teams phone call history (incoming, outgoing, missed) for the last 14 days,
from Microsoft's call records, to SharePoint "Claude Tools/AppFolio Feed/Private/calls.json".

Read-only (CallRecords.Read.All). Prints only counts, never names or numbers.
Voicemails arrive as emails and come through pull_mail.py.
"""
import datetime
import json
import sys
import urllib.error
import urllib.request

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import pull_work_orders as wo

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


def main():
    token = wo.graph_token()
    now = datetime.datetime.now(datetime.timezone.utc)
    frm = (now - datetime.timedelta(days=DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    to = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    calls, status = [], {}
    for kind in ("getPstnCalls", "getDirectRoutingCalls"):
        url = f"https://graph.microsoft.com/v1.0/communications/callRecords/{kind}(fromDateTime={frm},toDateTime={to})"
        n, seen = 0, set()
        while url:
            if url in seen or len(seen) >= 500 or not url.startswith("https://graph.microsoft.com/"):
                status[kind] = "pagination incomplete"; break
            seen.add(url)
            try:
                s, page = get(url, token)
            except Exception:
                s, page = "read failed", {}
            if s != 200 or not isinstance(page, dict) or not isinstance(page.get("value"), list):
                status[kind] = f"{s} {(page or {}).get('_err', '')}"
                break
            for c in page.get("value", []):
                calls.append({"source": kind[3:], "start": c.get("startDateTime"), "end": c.get("endDateTime"),
                              "seconds": c.get("duration"), "type": c.get("callType"),
                              "user": c.get("userPrincipalName") or c.get("userDisplayName"),
                              "caller": c.get("callerNumber"), "callee": c.get("calleeNumber"),
                              "end_reason": c.get("finalSipCodePhrase") or c.get("finalSipCode"),
                              "id": c.get("id") or c.get("callId")})
                n += 1
            url = page.get("@odata.nextLink")
        status.setdefault(kind, f"ok {n}")
        print(f"{kind}: {status[kind]}")
    calls.sort(key=lambda c: c.get("start") or "", reverse=True)
    doc = {"fetched_at": now.isoformat(timespec="seconds"), "days": DAYS, "status": status,
           "row_count": len(calls), "calls": calls}
    ok = len(status)==2 and all(v.startswith("ok") for v in status.values())
    if ok:
        try:
            doc["complete"] = True
            wo.checked_upload(doc, "Private/calls.json")
        except (Exception, SystemExit) as _e:
            import traceback; print('ERROR:', repr(_e)); traceback.print_exc()
            ok = False
            status["upload"] = "failed"
    wo.write_status("calls_status.json", ok, fetched_at=doc["fetched_at"], row_count=len(calls), status=status)
    if not ok:
        raise SystemExit("Call feed incomplete")


if __name__ == "__main__":
    main()
