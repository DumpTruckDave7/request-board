#!/usr/bin/env python3
"""Paragon contact list -> every staff member's Outlook contacts (Teams caller ID).

Sources (read only):
  - AppFolio owner, tenant and vendor directories, saved every 15 minutes by
    pull_appfolio_reports.py to SharePoint "Claude Tools/AppFolio Feed/".
  - The SharePoint prospect list (Prospective New Clients / Onboarding List).
  - "Claude Tools/Contact Sync/inputs/carryover.json": contacts kept from the old
    master (email, ClerkChat, work orders, investors, prospective tenants).

Each staff mailbox gets the same list. Contacts this script owns carry a hidden
key (an Outlook extended property). It creates and updates only those, adopts an
existing contact with the same phone number instead of making a duplicate, and
never deletes anything: contacts that drop off the list are only counted.

MODE=dry (default) builds the list and checks access without writing contacts.
MODE=write applies it. Prints counts only, never names or numbers.
"""
import datetime
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import pull_work_orders as wo

G = "https://graph.microsoft.com/v1.0"
SITE = ("propertieswithparagon.sharepoint.com,ef4a6170-4cf2-4058-af52-29b7ec84fdce,"
        "8cb9b909-d454-4423-ac67-97b070de4984")
FEED = "Claude Tools/AppFolio Feed"
CS = "Claude Tools/Contact Sync"
STAFF = [s.strip() for s in os.environ.get("CONTACT_MAILBOXES", ",".join([
    "David.Tyree@propertieswithparagon.com", "Eric.Bonick@propertieswithparagon.com",
    "Matthew.Nelson@propertieswithparagon.com", "Brian.Fidler@propertieswithparagon.com",
    "Biquiana.Rivas@propertieswithparagon.com", "Matthew.Asher@propertieswithparagon.com",
])).split(",") if s.strip()]
KEY_PROP = "String {6b1f3e2a-8c4d-4f6e-9a1b-2c3d4e5f6a7b} Name ParagonContactKey"
HASH_PROP = "String {6b1f3e2a-8c4d-4f6e-9a1b-2c3d4e5f6a7b} Name ParagonContactHash"
TENANT_PROSPECT_DAYS = 28
MODE = os.environ.get("MODE", "dry")
TOKEN = None


def req(method, url, body=None, raw=False):
    data = None if body is None else (body if raw else json.dumps(body).encode())
    h = {"Authorization": "Bearer " + TOKEN}
    if body is not None and not raw:
        h["Content-Type"] = "application/json"
    if not url.startswith("/") and not url.startswith(G + "/"):
        raise ValueError("Invalid Graph page URL")
    r = urllib.request.Request(url if url.startswith("http") else G + url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=wo.TIMEOUT) as resp:
            t = resp.read()
            return resp.status, (json.loads(t) if t and not raw else t)
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read()).get("error", {}).get("code", "")
        except Exception:
            err = ""
        return e.code, {"_err": err}


def sp_path(p):
    return f"/drives/{wo.DRIVE_ID}/root:/" + urllib.parse.quote(p) + ":"


def sp_json(p):
    r = urllib.request.Request(G + sp_path(p) + "/content", headers={"Authorization": "Bearer " + TOKEN})
    try:
        with urllib.request.urlopen(r, timeout=wo.TIMEOUT) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        print(f"read {p.split('/')[-1]}: {e.code}")
        return None


def sp_put(p, obj):
    s, _ = req("PUT", sp_path(p) + "/content", json.dumps(obj, indent=1).encode(), raw=True)
    print(f"save {p.split('/')[-1]}: {s}")
    if s not in (200, 201):
        raise RuntimeError("SharePoint write not confirmed")


# ---------- building the list ----------
SUFFIX = r"(St|Street|Ave|Avenue|Dr|Drive|Rd|Road|Cir|Circle|Ln|Lane|Blvd|Boulevard|Ct|Court|Pl|Place|Way|Pkwy|Parkway|Ter|Terrace|Plz|Plaza|Trl|Trail|Hwy|Loop|Pt|Point|Sq)"


def street(addr):
    a = re.sub(r"\s*\(\d+%\)\s*$", "", str(addr or "")).strip()
    m = re.match(r"^(.*?\b" + SUFFIX + r"\b\.?(\s+(Apt|Unit|#)\s*\S+)?)", a, re.I)
    s = m.group(1) if m else a.split(",")[0]
    return re.sub(r"\s+", " ", s).strip(" ,")


def person(name):
    n = str(name or "").strip()
    if "," in n and n.count(",") == 1 and not re.search(r"\b(LLC|Inc|Trust|LP|Corp|Company)\b", n, re.I):
        last, first = [x.strip() for x in n.split(",")]
        n = f"{first} {last}".strip()
    return re.sub(r"\s+", " ", n)


def phones(text):
    out = []
    for kind, num in re.findall(r"(?:(\w[\w ]*?):\s*)?(\+?1?[\s.(-]*\d{3}[\s.)-]*\d{3}[\s.-]*\d{4})", str(text or "")):
        d = re.sub(r"\D", "", num)[-10:]
        if len(d) == 10 and d not in [x[1] for x in out]:
            out.append(((kind or "").lower(), d))
    return out


def fmt(d):
    return f"({d[:3]}) {d[3:6]}-{d[6:]}"


def rows(obj):
    if not isinstance(obj, dict) or obj.get("complete") is False or not isinstance(obj.get("results"), list):
        raise ValueError("Contact source missing or incomplete")
    return obj["results"]


def build():
    want = {}

    def add(key, display, given, role, company, address, nums, email, src):
        if not nums:
            return
        want[key] = {"display": display[:250], "given": given, "role": role, "company": company,
                     "address": address, "phones": nums[:3], "email": email, "src": src}

    owners = rows(sp_json(f"{FEED}/owner_directory.json"))
    for o in owners:
        nm = person(o.get("name"))
        props = [p for p in re.split(r"\)\s*,?\s*", str(o.get("properties_owned") or "")) if p.strip()]
        tail = f"{len(props)} properties" if len(props) > 1 else (street(props[0]) if props else "")
        add(f"o{o.get('owner_id')}", f"{nm} - Owner" + (f" - {tail}" if tail else ""), nm, "Owner",
            "Paragon Owner", tail, phones(o.get("phone_numbers")), o.get("email") or "", "AppFolio owners")
    tenants = rows(sp_json(f"{FEED}/tenant_directory.json"))
    for t in tenants:
        if str(t.get("status") or "").lower() in ("past", "evict"):
            continue
        nm = person(t.get("tenant") or f"{t.get('first_name','')} {t.get('last_name','')}")
        st = street(t.get("property_street") or t.get("property_address") or t.get("property_name"))
        if t.get("unit") and str(t.get("unit")) not in st:
            st = f"{st} #{t.get('unit')}"
        em = str(t.get("emails") or "").split(",")[0].strip()
        add(f"t{t.get('selected_tenant_id') or t.get('occupancy_id')}", f"{nm} - Tenant - {st}", nm, "Tenant",
            "Paragon Tenant", st, phones(t.get("phone_numbers")), em, "AppFolio tenants")
    vendors = rows(sp_json(f"{FEED}/vendor_directory.json"))
    for v in vendors:
        co = (v.get("company_name") or person(v.get("name")) or "").strip()
        trade = str(v.get("vendor_trades") or "").split(",")[0].strip()
        add(f"v{v.get('vendor_id')}", f"{co} - Vendor" + (f" - {trade}" if trade else ""), co, "Vendor",
            "Paragon Vendor", trade, phones(v.get("phone_numbers")), v.get("email") or "", "AppFolio vendors")
    n_pro = prospects(add)
    carry_doc = sp_json(f"{FEED}/Contacts/carryover.json")
    if not isinstance(carry_doc, dict) or carry_doc.get("complete") is False or not isinstance(carry_doc.get("contacts"), list):
        raise ValueError("Carryover contact source missing or incomplete")
    carry = carry_doc["contacts"]
    cutoff = (datetime.date.today() - datetime.timedelta(days=TENANT_PROSPECT_DAYS)).isoformat()
    have_phone = {p[1] for w in want.values() for p in w["phones"]}
    n_car = 0
    for c in carry:
        if c.get("role") == "Prospect" and str(c.get("last") or "")[:10] < cutoff:
            continue
        nums = [p for p in phones(" ".join(c.get("phones") or [])) if p[1] not in have_phone]
        if not nums:
            continue
        add("c" + str(c.get("key")), c.get("display") or c.get("name") or "", c.get("name") or "",
            c.get("role") or "Contact", "Paragon " + (c.get("role") or "Contact"), c.get("prop") or "",
            nums, c.get("email") or "", "Carry-over")
        have_phone.update(p[1] for p in nums)
        n_car += 1
    print(f"list: {len(owners)} owners, {len(tenants)} tenant rows, {len(vendors)} vendors, "
          f"{n_pro} prospects, {n_car} carried over -> {len(want)} contacts")
    return want


def prospects(add):
    s, lists = req("GET", f"/sites/{SITE}/lists?$select=id,displayName&$top=200")
    if s != 200:
        print(f"prospect list: lists {s} {lists.get('_err','')}")
        raise ValueError("Unable to list prospect sources")
    if not isinstance(lists.get("value"), list) or lists.get("@odata.nextLink"):
        raise ValueError("Prospect source discovery incomplete")
    lst = next((l for l in lists.get("value", []) if re.search(r"prospect|onboarding", l["displayName"], re.I)
                and not re.search(r"tenant", l["displayName"], re.I)), None)
    if not lst:
        print("prospect list: not found among " + "; ".join(sorted(l["displayName"] for l in lists.get("value", []))))
        raise ValueError("Prospect list not found")
    url, n, keys = f"/sites/{SITE}/lists/{lst['id']}/items?$expand=fields&$top=200", 0, set()
    seen = set()
    while url:
        if url in seen or len(seen) >= 500:
            raise ValueError("Prospect pagination incomplete")
        seen.add(url)
        s, page = req("GET", url)
        if s != 200 or not isinstance(page.get("value"), list):
            raise ValueError("Prospect items incomplete")
        for it in page.get("value", []):
            f = it.get("fields", {})
            keys.update(f.keys())
            nm = person(f.get("Title") or f.get("OwnerName") or f.get("Name") or "")
            ph = phones(" ".join(str(v) for k, v in f.items() if re.search(r"phone|cell|mobile", k, re.I)))
            addr = street(next((str(v) for k, v in f.items() if re.search(r"address|property", k, re.I) and v), ""))
            stage = str(next((v for k, v in f.items() if re.search(r"stage", k, re.I)), ""))
            if re.match(r"\s*8", stage):  # signed, they're an owner in AppFolio now
                continue
            em = str(next((v for k, v in f.items() if re.search(r"e-?mail", k, re.I) and v), ""))
            if nm and ph:
                add(f"p{it['id']}", f"{nm} - Owner Prospect" + (f" - {addr}" if addr else ""), nm,
                    "Owner Prospect", "Paragon Owner Prospect", addr, ph, em, "Prospect list")
                n += 1
        url = page.get("@odata.nextLink")
    print(f"prospect list '{lst['displayName']}': fields seen {len(keys)}")
    return n


# ---------- writing contacts ----------
def body_for(key, w):
    h = hashlib.sha1(json.dumps(w, sort_keys=True).encode()).hexdigest()[:16]
    ph = w["phones"]
    mobile = next((p[1] for p in ph if "mob" in p[0] or "cell" in p[0]), ph[0][1])
    others = [fmt(p[1]) for p in ph if p[1] != mobile][:2]
    b = {"displayName": w["display"], "fileAs": w["display"], "givenName": w["display"], "surname": "",
         "companyName": w["company"], "jobTitle": w["role"], "mobilePhone": fmt(mobile),
         "businessPhones": others, "categories": ["Paragon"],
         "personalNotes": f"Paragon contact list ({w['src']}). {w['address']}".strip(),
         "singleValueExtendedProperties": [{"id": KEY_PROP, "value": key}, {"id": HASH_PROP, "value": h}]}
    b["emailAddresses"] = [{"address": w["email"], "name": w["display"]}] if "@" in str(w["email"]) else []
    return b, h


def existing(mb):
    url = (f"/users/{urllib.parse.quote(mb)}/contacts?" + urllib.parse.urlencode({
        "$select": "id,displayName,mobilePhone,homePhones,businessPhones,categories", "$top": "250",
        "$expand": f"singleValueExtendedProperties($filter=id eq '{KEY_PROP}' or id eq '{HASH_PROP}')"}, quote_via=urllib.parse.quote))
    out, seen = [], set()
    while url:
        if url in seen or len(seen) >= 500:
            return 500, "Contact pagination incomplete"
        seen.add(url)
        s, page = req("GET", url)
        if s != 200 or not isinstance(page.get("value"), list):
            return 500, "Contact read incomplete"
        out += page.get("value", [])
        url = page.get("@odata.nextLink")
    return 200, out


def sync_mailbox(mb, want):
    s, have = existing(mb)
    tag = mb.split("@")[0]
    if s != 200:
        print(f"{tag}: can't read contacts ({s} {have})")
        return {"mailbox": tag, "error": s}
    by_key, by_phone = {}, {}
    for c in have:
        props = {p["id"].split()[-1]: p["value"] for p in c.get("singleValueExtendedProperties") or []}
        if props.get("ParagonContactKey"):
            by_key[props["ParagonContactKey"]] = (c, props.get("ParagonContactHash"))
        for n in [c.get("mobilePhone")] + (c.get("homePhones") or []) + (c.get("businessPhones") or []):
            d = re.sub(r"\D", "", str(n or ""))[-10:]
            if len(d) == 10:
                by_phone.setdefault(d, c)
    st = {"mailbox": tag, "had": len(have), "created": 0, "updated": 0, "adopted": 0, "same": 0,
          "off_list": len([k for k in by_key if k not in want]), "failed": 0}
    used = {c["id"] for c, _ in by_key.values()}
    for key, w in want.items():
        b, h = body_for(key, w)
        if key in by_key:
            c, old = by_key[key]
            if old == h:
                st["same"] += 1
                continue
            act, url, m = "updated", f"/users/{urllib.parse.quote(mb)}/contacts/{c['id']}", "PATCH"
        else:
            c = next((by_phone[p[1]] for p in w["phones"] if p[1] in by_phone and by_phone[p[1]]["id"] not in used), None)
            if c:
                used.add(c["id"])
                act, url, m = "adopted", f"/users/{urllib.parse.quote(mb)}/contacts/{c['id']}", "PATCH"
            else:
                act, url, m = "created", f"/users/{urllib.parse.quote(mb)}/contacts", "POST"
        if MODE != "write":
            st[act] += 1
            continue
        s, _ = req(m, url, b)
        st[act if s in (200, 201) else "failed"] += 1
    print(f"{tag}: " + ", ".join(f"{k} {v}" for k, v in st.items() if k != "mailbox"))
    return st


def main():
    global TOKEN
    TOKEN = wo.graph_token()
    want = build()
    stats = [sync_mailbox(mb, want) for mb in STAFF]
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    sp_put(f"{FEED}/Contacts/contact_list.json", {"built_at": now, "mode": MODE, "count": len(want),
                                        "contacts": [{"key": k, **v} for k, v in sorted(want.items(), key=lambda x: x[1]["display"])]})
    ok = bool(stats) and all("error" not in s and not s.get("failed") for s in stats)
    sp_put(f"{FEED}/Contacts/sync_status.json", {"at": now, "mode": MODE, "ok": ok and MODE!="dry", "complete": ok and MODE!="dry", "count": len(want), "mailboxes": stats})


if __name__ == "__main__":
    try:
        main()
    except (Exception, SystemExit) as _e:
        import traceback; print('ERROR:', repr(_e)); traceback.print_exc()
        if TOKEN:
            sp_put(f"{FEED}/Contacts/sync_status.json", {"attempted_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "mode": MODE, "ok": False, "complete": False, "status": "Contact sync incomplete"})
        raise SystemExit("Contact sync incomplete")
