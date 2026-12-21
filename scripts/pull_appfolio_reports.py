#!/usr/bin/env python3
"""Pull more AppFolio reports (labor, billables, money, leases, people) and save
each one, unchanged, to SharePoint "Claude Tools/AppFolio Feed/<report>.json".

Run by .github/workflows/appfolio-reports.yml. Like pull_work_orders.py, this
prints only report names, status codes and counts, never any row data.
A report AppFolio refuses is logged and skipped; the others still save.
"""
import datetime
import json
import sys
import urllib.error
import urllib.request

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import pull_work_orders as wo  # shares keys, Graph upload and SharePoint folder

TODAY = datetime.date.today()
REPORTS = {
    # work order detail the work_order report leaves out
    "work_order_labor_summary": {"status_date": "all"},
    "work_order_billable_detail": {},
    # money
    "delinquency": {},
    "aged_payables_summary": {},
    # leases and units
    "rent_roll": {},
    "lease_expiration_detail": {"from_date": TODAY.isoformat(),
                                "to_date": (TODAY + datetime.timedelta(days=180)).isoformat()},
    "unit_vacancy": {},
    # people
    "owner_directory": {},
    "tenant_directory": {},
    "vendor_directory": {},
    "property_directory": {},
}


def fetch(name, filters):
    import base64
    db = wo.env("APPFOLIO_DB")
    basic = base64.b64encode(
        f"{wo.env('APPFOLIO_CLIENT_ID')}:{wo.env('APPFOLIO_CLIENT_SECRET')}".encode()).decode()
    headers = {"Authorization": "Basic " + basic, "Content-Type": "application/json",
               "Accept": "application/json"}
    url = f"https://{db}.appfolio.com/api/v2/reports/{name}.json"
    req = urllib.request.Request(url, data=json.dumps(filters).encode(), headers=headers, method="POST")
    rows, pages, seen = [], 0, set()
    tries = 0
    while True:
        try:
            with urllib.request.urlopen(req, timeout=wo.TIMEOUT) as r:
                page = json.loads(r.read())
        except urllib.error.HTTPError as e:
            e.read()
            if e.code in (429, 502, 503, 504) and tries < 3:
                wait = wo.retry_wait(e, tries)
                tries += 1
                print(f"{name}: HTTP {e.code}, waiting {wait}s and trying again")
                wo.time.sleep(wait)
                continue
            return e.code, None
        except urllib.error.URLError:
            return "no connection", None
        pages += 1
        if not isinstance(page.get("results"), list):
            return "invalid results", None
        rows.extend(page["results"])
        nxt = page.get("next_page_url")
        if not nxt:
            break
        if pages >= 200 or nxt in seen:
            return "pagination incomplete", None
        seen.add(nxt)
        if not nxt.startswith(f"https://{db}.appfolio.com/"):
            return "bad next page host", None
        req = urllib.request.Request(nxt, headers=headers, method="GET")
    return 200, rows


def main():
    summary = {}
    for name, filters in REPORTS.items():
        try:
            status, rows = fetch(name, filters)
        except (Exception, SystemExit) as _e:
            import traceback; print('ERROR:', repr(_e)); traceback.print_exc()
            status, rows = "fetch failed", None
        if rows is None:
            print(f"{name}: AppFolio {status}, skipped")
            summary[name] = {"status": status, "complete": False}
            continue
        doc = {"fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
               "source": f"AppFolio Reports API v2, {name} report", "filters": filters,
               "status": 200, "complete": True, "row_count": len(rows), "results": rows}
        content = json.dumps(doc, ensure_ascii=False).encode("utf-8")
        try:
            up = wo.checked_upload(doc, f"{name}.json")
        except (Exception, SystemExit) as _e:
            import traceback; print('ERROR:', repr(_e)); traceback.print_exc()
            summary[name] = {"status": "upload failed", "complete": False}
            continue
        print(f"{name}: AppFolio 200, {len(rows)} rows; SharePoint {up}")
        summary[name] = {"status": 200, "complete": True, "fetched_at": doc["fetched_at"], "rows": len(rows),
                         "columns": sorted(rows[0].keys()) if rows else []}
    complete = all(v["complete"] for v in summary.values())
    wo.write_status("reports_index.json", complete, fetched_at=wo.utc_now(), reports=summary)
    print("index saved")
    if not complete:
        raise SystemExit("At least one report incomplete")


if __name__ == "__main__":
    main()
