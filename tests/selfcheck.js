// Board self-check: opens board.html in headless Chrome with test cards and
// checks the basics still work. Run: node tests/selfcheck.js [path-to-board.html]
// Exits 1 if anything fails. Uses no real data and saves nothing.
const fs = require("fs"), path = require("path"), os = require("os");
const puppeteer = require(process.env.PUPPETEER_PATH || "puppeteer-core");

const src = process.argv[2] || path.join(__dirname, "..", "board.html");
const html = fs.readFileSync(src, "utf8").replace(/<script[^>]*gate\.js[^>]*><\/script>/g, "");
const tmp = path.join(os.tmpdir(), "selfcheck-board.html");
fs.writeFileSync(tmp, html);

const CARDS = [
  { id: 1, cat: "tcomm", st: "move", prop: "TEST 1 Check Ln", task: "Normal card", next: "Do the thing", sub: "", due: "2026-12-30", tl: [["Dec 19", "Added", "Board"]], notes: [], key: "TEST-1", owner: "Test Owner", tenant: "Test Tenant", claude: "Test." },
  { id: 900000001, src: "appfolio", cat: "wo", st: "over", prop: "TEST 2 Feed Ave", task: "AppFolio work order with a long description ".repeat(30), next: "Assign it", sub: "AppFolio: New", due: "2026-12-01", tl: Array.from({ length: 25 }, (_, k) => ["Dec " + (k + 1), "Timeline line " + k, "AppFolio"]), notes: [], key: "WO-9-1", wo: "9-1", owner: "Test Owner", tenant: "Test Tenant", link: "https://example.com", af: {} },
];

(async () => {
  const exe = process.env.CHROME || ["/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium"].find(p => fs.existsSync(p));
  const browser = await puppeteer.launch({ executablePath: exe, headless: "new", args: ["--no-sandbox", "--disable-gpu"] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  const errors = [];
  page.on("pageerror", e => errors.push("page error: " + e.message));
  await page.goto("file://" + tmp, { waitUntil: "load" });
  await new Promise(r => setTimeout(r, 1500));

  const results = await page.evaluate(async (CARDS) => {
    const out = [];
    const ok = (name, pass, info) => out.push({ name, pass: !!pass, info: info || "" });
    const wait = ms => new Promise(r => setTimeout(r, ms));
    try {
      // no network, no saving
      window.saveCard = async () => true; window.prosNote = async () => {};
      let copied = ""; window.copyText = (t) => { copied = t; };
      window.token = async () => "x";
      curBoard = "David Tyree"; me = "David Tyree";
      items.length = 0; const KS = (typeof CATS !== "undefined" ? CATS : []).map(c => c.k).filter(k => k !== "test" && k !== "pros" && k !== "skills"); CARDS.forEach(c => { const x = JSON.parse(JSON.stringify(c)); if (!KS.includes(x.cat)) x.cat = x.src ? (KS.includes("wo") ? "wo" : KS[1]) : KS[0]; items.push(x); });
      try { norm(); } catch (e) {}
      try { closed.clear(); } catch (e) {}
      render();
      ok("Cards render", document.querySelectorAll(".row.item").length >= 2, document.querySelectorAll(".row.item").length + " rows");
      { const dz = { id: 998801, cat: "tcomm", st: "done", doneOn: "2026-12-21T10:00:00Z", prop: "ZZSEARCH 1 Elm St", task: "finished thing", next: "Done", sub: "", tl: [], notes: [] };
        const az = { id: 998802, cat: "tcomm", st: "move", prop: "ZZSEARCH 2 Elm St", task: "open thing", next: "Call", sub: "", tl: [], notes: [] };
        items.push(dz, az); view.st = "all"; view.cat = ""; view.q = "zzsearch"; render();
        const g = [...document.querySelectorAll("#rows .grp.done-grp")];
        ok("Search shows active and completed tasks", !!document.querySelector('.row.item[data-rid="998801"]') && !!document.querySelector('.row.item[data-rid="998802"]'));
        ok("Completed search results sit under a Completed heading", g.length === 1 && /Completed \(1\)/.test(g[0].textContent) && g[0].compareDocumentPosition(document.querySelector('.row.item[data-rid="998801"]')) & Node.DOCUMENT_POSITION_FOLLOWING);
        ok("Completed result is marked Completed", /Completed/.test(document.querySelector('.row.item[data-rid="998801"] .stb').textContent) && document.querySelector('.row.item[data-rid="998801"]').classList.contains("is-done"));
        view.q = ""; render();
        ok("Without a search, completed tasks stay off the main list", !document.querySelector('.row.item[data-rid="998801"]'));
        items.splice(items.indexOf(dz), 1); items.splice(items.indexOf(az), 1); render(); }

      // card panel: normal card
      openDr(1); await wait(300);
      const dr = document.getElementById("dr");
      ok("Card panel opens", dr && dr.classList.contains("open"));
      ok("Note box on a normal card", !!document.getElementById("noteIn"));
      // card panel: AppFolio card, long content must scroll inside the panel
      openDr(900000001); await wait(300);
      ok("Note box on an AppFolio card", !!document.getElementById("noteIn"));
      const scrollable = dr.scrollHeight > dr.clientHeight;
      dr.scrollTop = 99999;
      const ni = document.getElementById("noteIn"), r = ni && ni.getBoundingClientRect();
      ok("Long card panel scrolls to the note box", scrollable && r && r.bottom <= innerHeight && r.top >= 0, "scrollHeight " + dr.scrollHeight + " / " + dr.clientHeight);
      // typing a note keeps it on the card
      openDr(1); await wait(200);
      document.getElementById("noteIn").value = "self-check note";
      addNote(1); await wait(200);
      const c1 = items.find(x => x.id === 1);
      ok("Adding a note saves it on the card", (c1.notes || []).some(n => n.text === "self-check note"));
      closeDr(); await wait(200);

      // check mark: completes, shows undo, undo restores
      done(1); await wait(4500);
      ok("Check mark completes the card", items.find(x => x.id === 1).st === "done");
      const up = document.getElementById("undoPop");
      ok("Undo panel shows", up && up.classList.contains("show"));
      try { undoDone(1); } catch (e) {}
      await wait(1200);
      ok("Undo puts the card back", items.find(x => x.id === 1).st !== "done");

      // new owner lead form fits without scrolling
      addLead(); await wait(400);
      const body = document.querySelector(".lc-body");
      ok("New lead form opens", !!body);
      ok("Time pickers are a scrolling list", document.getElementById("lc-fut") && document.getElementById("lc-fut").tagName === "SELECT" && document.getElementById("lc-fut").options.length > 40);
      ok("New lead form fits with no scrolling", body && body.scrollHeight <= body.clientHeight + 2, body ? body.scrollHeight + " / " + body.clientHeight : "");
      closeSrc(); await wait(200);

      // owner lead rows show a copy button for the phone number
      if (typeof CATS !== "undefined" && CATS.some(c => c.k === "pros")) {
        items.push({ id: 800000999, src: "prospects", prosId: 999, cat: "pros", f: { Title: "Test Lead", Phone_x0020_Number: "(402) 555-0100", Stage: "1- Initial Call" }, stage: "1- Initial Call", pm: "", st: "move", prop: "TEST 3 Lead Rd", owner: "Test Lead", task: "Test Lead (prospective owner)", next: "Set a follow-up date", sub: "", tl: [], notes: [] });
        try { closed.clear(); } catch (e) {} render(); await wait(200);
        ok("Owner lead has no phone copy button", !document.querySelector('.row.item[data-rid="800000999"] .cpyph'));
        items.splice(items.findIndex(x => x.id === 800000999), 1); render();
      }
      { const pc = prosCard({ id: 4242, createdDateTime: "2026-12-01T00:00:00Z", fields: { Title: "Prop Test", Stage: "1- Initial Call", Notes: "old note\n[Dec 20 Claude] PROPOSED: 7 - They Don't Like Us | House sold." } });
        ok("Claude lead proposal waits on Bolt", pc.knocked && pc.propStage === "7 - They Don't Like Us" && pc.propWhy === "House sold.", JSON.stringify([pc.knocked, pc.propStage, pc.propWhy]));
        const pd = prosCard({ id: 4243, fields: { Title: "Prop Test 2", Notes: "[Dec 20 Claude] PROPOSED: 7 - X | y\n[Dec 20 David Tyree] APPLIED: moved to 7 - X" } });
        ok("Applied lead proposal stops waiting", !pd.knocked);
        items.push(pc); norm(); render(); await wait(200);
        ok("Lead proposal counts on Bolt", knockedList().some(x => x.id === pc.id));
        items.splice(items.indexOf(pc), 1); render(); }
      // ---- Owner Pipeline clocks and fixes (12/20/2026) ----
      { const H = h => new Date(Date.now() - h * 36e5).toISOString();
        const mk = (n, lines) => { const c = prosCard({ id: 5000 + n, createdDateTime: H(200), fields: { Title: "Pipe " + n, Stage: "4 - David", PropertyManager: "David Tyree", Notes: lines.join("\n") } }); prosState(c); return c; };
        const L = (step, h) => "[Dec 20 Claude] STEP: " + step + " @" + H(h) + " | test";
        let c = mk(1, [L("Inspection done", 2)]); ok("Lead: inspection done, under 24h is To Do", c.st === "move" && /send the inspection email/.test(c.next), c.st + " " + c.next);
        c = mk(2, [L("Inspection done", 30)]); ok("Lead: inspection email yellow at 24h", c.st === "today", c.st);
        c = mk(3, [L("Inspection done", 50)]); ok("Lead: inspection email red at 48h", c.st === "over", c.st);
        c = mk(4, [L("Inspection done", 60), L("Inspection email sent", 10)]); ok("Lead: email sent waits on owner", c.st === "wait", c.st);
        c = mk(5, [L("Inspection done", 99), L("Inspection email sent", 50)]); ok("Lead: no owner reply yellow at 48h", c.st === "today", c.st);
        c = mk(6, [L("Inspection done", 99), L("Inspection email sent", 80)]); ok("Lead: no owner reply red at 72h", c.st === "over", c.st);
        c = mk(7, [L("Inspection email sent", 80), L("Owner replied", 5)]); ok("Lead: owner replied, PMA due, To Do", c.st === "move" && /Send the PMA/.test(c.next), c.st);
        c = mk(8, [L("Owner replied", 30)]); ok("Lead: PMA not sent yellow at 24h", c.st === "today", c.st);
        c = mk(9, [L("Owner replied", 50)]); ok("Lead: PMA not sent red at 48h", c.st === "over", c.st);
        c = mk(10, [L("Owner replied", 60), L("PMA sent", 20)]); ok("Lead: PMA sent waits under 48h", c.st === "wait", c.st);
        c = mk(11, [L("Owner replied", 99), L("PMA sent", 50)]); ok("Lead: unsigned PMA red after 48h", c.st === "over" && /not signed/.test(c.next), c.st);
        c = mk(12, [L("PMA sent", 200)]); ok("Lead: unsigned PMA stays red every day", c.st === "over", c.st);
        c = mk(13, ["[Dec 20 Claude] Follow up day: 2099-01-01"]); ok("Lead without steps keeps follow-up rules", c.st === "wait", c.st);
        // automatic flip to New Owners
        const before = items.length; c = mk(14, [L("PMA sent", 30), L("PMA signed", 1)]); c.id = 1600005014; items.push(c);
        let patched = null; const lfP = window.lfPatch; window.lfPatch = async (i, ch) => { patched = ch; Object.assign(i.f, ch) };
        const sc = window.saveCard; window.saveCard = async () => true;
        await pipeFlip(); window.lfPatch = lfP; window.saveCard = sc;
        const nc = items.find(x => x.key === "lead-5014");
        ok("Signed PMA makes a New Owners card", !!nc && nc.cat === "onb" && nc.steps && nc.steps.a4 && /AppFolio owner created/.test(onbProg(nc).next.label), nc ? onbProg(nc).next.label : "none");
        ok("Signed PMA sets the lead to Contract Signed and leaves the pipeline", patched && patched.Stage === "8 - Contract Signed" && !items.includes(c));
        await pipeFlip(); ok("Flip never makes a second card", items.filter(x => x.key === "lead-5014").length === 1);
        const other = mk(15, [L("PMA signed", 1)]); other.pm = "Brian Fidler"; other.stage = "6 - Brian"; items.push(other); await pipeFlip();
        ok("Flip only lands on the lead's PM board", !items.some(x => x.key === "lead-5015")); items.splice(items.indexOf(other), 1);
      { const base = { id: 7, st: "move", next: "a", sub: "x", tl: [["d", "one", "Board"]], notes: [] };
        const mine = { ...base, next: "mine", tl: base.tl.concat([["d", "mine", "Board"]]) };
        const theirs = { ...base, st: "wait", sub: "theirs", tl: base.tl.concat([["d", "theirs", "Board"]]) };
        mergeCard3(mine, theirs, base);
        ok("Save conflict keeps both people's changes", mine.next === "mine" && mine.st === "wait" && mine.sub === "theirs" && mine.tl.length === 3, JSON.stringify(mine));
        const m0 = me; me = "Brian Fidler"; let err = ""; try { await loadBoard("David Tyree") } catch (e) { err = e.message } me = m0;
        ok("Only David and Eric open other boards", /Only David and Eric/.test(err), err);
        ok("Lead belongs to one person, David by default", leadOwner({ stage: "1- Initial Call" }) === "David Tyree" && leadOwner({ pm: "Brian Fidler", stage: "4 - David" }) === "Brian Fidler");
      { const l1 = { id: 1600009001, src: "prospects", cat: "pros", pm: "Matthew Nelson", stage: "11 - New Owner (Onboarding)", st: "move", prop: "TEST 11 Ln", owner: "Stage Eleven", task: "Stage Eleven (prospective owner)", next: "n", tl: [], notes: [], f: {} };
        items.push(l1); closed.delete("pros"); closed.delete("prosMatthew Nelson"); render(); await wait(100);
        ok("Owner leads are grouped by employee", [...document.querySelectorAll(".grp.sub span")].some(e => /Matthew Nelson/.test(e.textContent)) && !!document.querySelector('.row.item[data-rid="1600009001"]'));
        ok("Lead strip doesn't repeat the owner name", !/Stage Eleven[\s\S]*Stage Eleven[\s\S]*Stage Eleven/.test(document.querySelector('.row.item[data-rid="1600009001"]').textContent));
        dropItem(l1);
        const c = { id: 994002, cat: "tcomm", st: "move", prop: "TEST CC", task: "t", next: "n", notes: [], tl: [["Dec 18", "Tenant: hi", "ClerkChat", 0, "cc:4025550100"]] }; items.push(c); openDr(c.id); await wait(100);
        ok("ClerkChat timeline line opens the ClerkChat conversation", /ccOpen\(event,'4025550100'\)/.test(document.querySelector("#dr .tl").innerHTML)); closeDr(); dropItem(c);
        ok("No countdown threats in lead steps", !/red at \d\d/i.test(document.documentElement.innerHTML.replace(/<script[\s\S]*?<\/script>/g, ""))); }
      { const c = { id: 994001, cat: "tcomm", st: "move", prop: "TEST Later", task: "t", next: "n", tl: [], notes: [], confirm: "Should I close it?" }; items.push(c);
        c.snooze = { until: "2099-01-10", why: "Wait for the owner" }; norm();
        ok("Remind me later hides the card until the date", c.st === "wait" && /Reminder Jan 10/.test(dueTxt(c)) && !c.confirm);
        c.snooze = { until: "2000-01-10", why: "Wait for the owner", q: "Should I close it?" }; norm();
        ok("Reminder comes back with the reason", /You asked to be reminded today: Wait for the owner/.test(c.confirm || ""));
        dropItem(c);
        c.tl = [["Dec 18", "Dilip Venkatesh: " + "x".repeat(400), "Email", 0, "https://outlook.office.com/x"]]; items.push(c); openDr(c.id); await wait(100);
        const tl = document.querySelector("#dr .tl"); ok("Timeline names who, trims long emails and links to the thread", tl && /Dilip Venkatesh:/.test(tl.textContent) && /Read it/.test(tl.textContent) && !!tl.querySelector('a[href="https://outlook.office.com/x"]'));
        ok("No Open in AppFolio button on the card", !/Open in AppFolio/.test(document.getElementById("dr").textContent)); closeDr(); dropItem(c); }
      { const d = document.createElement("div"); d.innerHTML = adviceHtml({ advice: { text: "You put this work order in with Matt but haven't heard back since Thursday. Shoot him a quick text asking for his timeline.", at: "2026-12-20T15:00:00Z" } });
        ok("Card shows Claude's two-sentence advice", /CLAUDE'S ADVICE/.test(d.textContent) && /Shoot him/.test(d.textContent)); }
      { const pg = PROP_GRP; PROP_GRP = { 1: "3", 2: "5", 3: "4", 4: "3, 8" };
        const on = (id, u) => feedOnBoard({ property_id: id, assigned_user: u || "" }, "David Tyree");
        ok("Work orders follow the AppFolio property group", !on(1) && on(2) && !on(3) && !on(1, "David Tyree") && feedOnBoard({ property_id: 1 }, "Matthew Nelson") && feedOnBoard({ property_id: 4 }, "Matthew Nelson"));
        PROP_GRP = pg; }
      { const H = h => new Date(Date.now() - h * 36e5).toISOString();
        const c = prosCard({ id: 6101, fields: { Title: "Undo", Notes: "[Dec 20 A] STEP: Owner replied @" + H(5) + " | x\n[Dec 20 A] STEP CLEARED: Owner replied | unticked" } });
        ok("Unticking a step undoes it", !c.pipe.reply);
        const c2 = prosCard({ id: 6102, fields: { Title: "Any order", Notes: "[Dec 20 A] STEP: PMA sent @" + H(5) + " | x" } });
        ok("Steps can be ticked in any order", c2.pipe.pma && !c2.pipe.insp);
        const d = document.createElement("div"); d.innerHTML = leadForm(c2);
        ok("Lead notes are editable in place", !!d.querySelector('textarea[data-lf="Notes"]') && d.querySelector("#noteIn").tagName === "TEXTAREA");
        ok("Onboarding steps are checkboxes", d.querySelectorAll('.pipe-st input[type="checkbox"]').length === 6);
        ok("Gold buttons sit inside the top box", !!document.querySelector(".titlebar>.tb-gold"));
      }
      { const mk = (id, extra) => Object.assign({ id, cat: "tcomm", st: "done", doneOn: "2026-12-21T10:00:00Z", prev: "move", prop: "TEST " + id, task: "t", next: "n", sub: "", tl: [["2026-12-21", "Closed by the sync", "Daily sync"]], notes: [] }, extra || {});
        const b = mk(991001, { think: { text: "Tenant said thanks, all good", receipt: "AppFolio text 12/20 9:14 AM", at: "2026-12-20T15:00:00Z" } }); items.push(b); norm();
        ok("Claude's belief close waits for a yes", !knockedList().includes(b) && /Claude believes this is done/.test(b.confirm || ""), b.confirm);
        jtcNo(991001); b.st = "done"; b.doneOn = "2026-12-21T10:00:00Z"; b.tl.push(["2026-12-21", "Closed by the sync", "Daily sync"]); norm();
        ok("A No sticks until a new message", !b.confirm, b.confirm);
        b.msgs = [{ at: "2026-12-22T10:00:00Z", text: "new" }]; b.st = "done"; norm();
        ok("A new message makes Claude's call stale", b.thinkStale === true);
        const many = []; for (let n = 0; n < 13; n++) { const c = mk(992000 + n, { closeKind: "fact", closeProof: "AppFolio shows WO-12-1 completed" }); items.push(c); many.push(c) } norm();
        await knockShow(); ok("More than 12 closes at once go card by card", many.every(c => !c.knocked && /over the 12 limit/.test(c.confirm || "")));
        many.forEach(c => dropItem(c));
        const d = document.createElement("div"); d.innerHTML = lanesHtml({ facts: [{ t: "WO completed", src: "AppFolio", at: "2026-12-20T15:00:00Z" }], think: { text: "Done", receipt: "" } });
        ok("Card shows Facts and Claude thinks separately", /Facts/.test(d.textContent) && /Claude thinks/.test(d.textContent) && /No receipt/.test(d.textContent));
        const u = mk(993001, { st: "move", next: "Call the owner" }); items.push(u); logAct(u, "Closed", "belief", "text"); u.st = "done"; u.next = "Done";
        u.actions[0].after = { st: "done", next: "Done" }; rowId[u.id] = "r993001"; rowTag[u.id] = "e1"; const of = window.fetch; let patched = null;
        window.fetch = async (url, o) => { if (/items\/r993001/.test(url)) { if (o && o.method === "PATCH") { patched = JSON.parse(o.body); return new Response(JSON.stringify({ "@odata.etag": "e2" }), { status: 200 }) } return new Response(JSON.stringify({ "@odata.etag": "e1", fields: { BoardPM: curBoard, CardId: u.id, CardJson: JSON.stringify(cardStore(u)) } }), { status: 200 }) } if (/items\?\$expand/.test(url)) return new Response(JSON.stringify({ value: [{ id: "r993001", "@odata.etag": "e1", fields: { BoardPM: curBoard, CardId: u.id, CardJson: JSON.stringify(cardStore(u)) } }] }), { status: 200 }); return of(url, o) };
        await claudeActions(); const ref = (window._CA.find(x => x.c.id === 993001) || {}).ref; await caUndo(ref); window.fetch = of;
        ok("Claude Actions undo puts the card back", u.st === "move" && u.next === "Call the owner", u.st + " " + u.next); try { closeSrc() } catch (e) {}
        dropItem(b); dropItem(u); }
      { DOX.clear(); const ks = CATS.map(c => c.k); ks.forEach(k => toggleEmpty(k)); const picks = ks.map(k => DOPICK[k]);
        ok("Open empty sections never repeat a Bolt scene", new Set(picks).size === Math.min(picks.length, SC20.length), picks.join(","));
        ks.forEach(k => toggleEmpty(k)); }
      { const H = h => new Date(Date.now() - h * 36e5).toISOString();
        const sp = prosCard({ id: 6001, createdDateTime: H(300), fields: { Title: "Only signed", Stage: "4 - David", Notes: "[Dec 20 Claude] STEP: PMA signed @" + H(1) + " | test" } }); sp.id = 1600006001; items.push(sp);
        const sc = window.saveCard, lp = window.lfPatch; window.saveCard = async () => true; window.lfPatch = async (i, ch) => Object.assign(i.f, ch);
        await pipeFlip(); window.saveCard = sc; window.lfPatch = lp;
        const oc = items.find(x => x.key === "lead-6001");
        ok("Signed PMA never fakes earlier steps", oc && !oc.steps.l4 && !oc.steps.l5 && !oc.steps.a1 && oc.steps.a4, oc ? Object.keys(oc.steps).join(",") : "none");
        ok("New owner card id is fixed per lead", oc && oc.id === 700006001); dropItem(oc);
        const rp = prosCard({ id: 6002, fields: { Title: "Repeat", Notes: "[Dec 20 A] STEP: Inspection done @" + H(50) + " | a\n[Dec 20 B] STEP: Inspection done @" + H(1) + " | b\n[Dec 20 C] STEP: PMA sent @not-a-date | c" } });
        ok("Repeated step keeps the first time; bad times ignored", rp.pipe.insp && Date.now() - Date.parse(rp.pipe.insp) > 49 * 36e5 && !rp.pipe.pma);
        const w = { id: 990078, cat: "wo", st: "wait", checkIn: "2000-01-01", prop: "T", task: "t", tl: [], notes: [] }; items.push(w); norm(); norm();
        ok("Expired check-in stays red on every refresh", w.st === "over", w.st); dropItem(w);
        const base = { id: 8, steps: { a: 1 }, tl: [], notes: [] }; const mine = { ...base, steps: { a: 1, b: 2 } }; const theirs = { ...base, steps: { a: 1, c: 3 } };
        mergeCard3(mine, theirs, base); ok("Two people ticking different steps keeps both", mine.steps.b === 2 && mine.steps.c === 3, JSON.stringify(mine.steps));
        const ok3 = { id: 9, cat: "wo", wo: "77-1", key: "WO 77-1", task: "Manual", tl: [] }; const kept = await withFeed([ok3]);
        ok("Numbered manual work order stays when the feed lacks it", !FEEDOK || kept.includes(ok3));
      }
      }
        items.splice(items.indexOf(nc), 1);
      }
      // ---- code review fixes ----
      { const f = leadForm({ id: 1600000777, f: { PropertyManager: "Matthew Nelson", Lead_x0020_Source: "Google", Stage: "1- Initial Call" } });
        const d = document.createElement("div"); d.innerHTML = f;
        const pmSel = d.querySelector('select[data-lf="PropertyManager"]');
        ok("Lead dropdowns keep full names", pmSel && pmSel.value === "Matthew Nelson" && [...pmSel.options].some(o => o.value === "David Tyree"), pmSel ? pmSel.value : "");
        ok("Lead form shows onboarding steps", /Onboarding steps/.test(f));
        ok("Lead ids don't share the renewal range", PROS_ID0 >= 1e9);
        const st = cardFields({ id: 1, task: "x", msgs: [{ text: "private" }], tl: [["Dec 1", "hi", "Email"], ["Dec 1", "kept", "Board"]], sub: "Base · Last message Dec 1 (Email)" });
        const j = JSON.parse(st.CardJson);
        ok("Private messages never saved into a card", !j.msgs && j.tl.length === 1 && j.sub === "Base", st.CardJson);
        ok("Other category exists", CATS.some(c => c.k === "other"));
        const w = { id: 990077, cat: "wo", st: "wait", checkIn: "2000-01-01", prop: "TEST", task: "t", tl: [], notes: [] }; items.push(w); norm();
        ok("Expired check-in on a waiting card comes due", w.st === "over", w.st); items.splice(items.indexOf(w), 1);
        const kept = await withFeed([{ id: 5, cat: "wo", task: "Manual repair task", tl: [] }]);
        ok("Manual work order task survives the feed", !FEEDOK || kept.some(x => x.id === 5));
      }
      // nuclear option copies a one-at-a-time plan
      items.find(x => x.id === 1).st = "over";
      nukePlan(); await wait(600);
      ok("Nuclear Option copies a plan", /one item at a time/i.test(copied), copied.slice(0, 60));

      // Claude-closed cards wait for David's click, then Bolt's knockout round closes them
      { const c2 = { id: 990001, cat: (CATS.find(c => c.k !== "test" && c.k !== "pros") || CATS[0]).k, st: "move", prop: "TEST 9 Knock Rd", task: "Knockout test", next: "", sub: "", tl: [], notes: [] }; items.push(c2); try { closed.clear(); } catch (e) {}
        c2.st = "done"; c2.closeKind = "fact"; c2.closeProof = "AppFolio shows WO completed"; c2.doneOn = "2026-12-21T10:00:00Z"; c2.tl = [["2026-12-21", "Closed by the sync", "Daily sync"]];
        norm(); render(); await wait(200);
        ok("Claude-closed card waits on Bolt", knockedList().some(x => x.id === c2.id) && !!document.getElementById("knockBadge"), JSON.stringify({k:knockedList().map(x=>x.id),st:c2.st,kn:c2.knocked,b:!!document.getElementById("knockBadge"),cl:clClosed(c2)}));
        boltClick(); await wait(300);
        ok("Bolt shows what Claude did first", !!document.querySelector("#koSum .ks-r"));
        document.getElementById("koSum").remove();
        knockShow(); await wait(900);
        ok("Knockout scoreboard shows", !!document.getElementById("koHud"));
        await wait(7000);
        ok("Knockout round closes the card", c2.st === "done" && !knockedList().length); }
      ok("Summary of changes button shows", !!document.querySelector("#undoPop .up-btn") && /SUMMARY/.test(document.querySelector("#undoPop").textContent));
      try { koSumShow(); } catch (e) {}
      ok("Summary of changes lists why", !!document.querySelector("#koSum .ks-r"));
      try { document.getElementById("koSum").remove(); } catch (e) {}
      // review fixes v265 (ChatGPT v261 audit)
      { const base = { cat: "wo", prop: "TEST 77 Fix St", task: "t", sub: "", tl: [], notes: [] };
        const y = Object.assign({ id: 994001, st: "move", next: "Call the vendor", confirm: "Is the vendor scheduling directly with the tenant?" }, base); items.push(y);
        const sc = window.saveCard; window.saveCard = async () => true; jtcYes(994001); await wait(50);
        ok("Yes to a non-done question keeps the card open", y.st !== "done" && !y.confirm && y.tl.some(r => /Answered Yes/.test(r[1])));
        const z = Object.assign({ id: 994002, st: "move", due: "2026-12-01", next: "Real next step" }, base); items.push(z); norm();
        laterForm(994002); $("lt-d").value = "2099-01-10"; saveLater(994002); await wait(50);
        ok("Remind me later keeps the real due date and turns green", z.due === "2026-12-01" && z.next === "Real next step" && z.st === "wait" && /was due/.test(dueTxt(z)), z.due + " " + z.st + " " + dueTxt(z));
        laterForm(994002); $("lt-d").value = "2000-01-01"; saveLater(994002); ok("A past reminder date is refused", z.snooze.until === "2099-01-10"); closeSrc();
        window.saveCard = async () => false; const f = Object.assign({ id: 994003, st: "move", next: "x" }, base); items.push(f); const r = await done0(994003);
        ok("A failed save puts the card back", r === false && f.st === "move" && !f.doneOn, f.st);
        window.saveCard = sc;
        toast('<img src=x id="evil">'); ok("Toasts show text, never markup", !document.querySelector("#toast img"));
        ok("Only https links are allowed", safeUrl("javascript:alert(1)") === "" && safeUrl("https://x.test/a") === "https://x.test/a");
        ok("Weak proof becomes a question, not a close", (() => { const k = Object.assign({ id: 994004, st: "done", doneOn: "2026-12-21T10:00:00Z", prev: "move", closeKind: "fact", closeProof: "ok", tl: [["2026-12-21", "Closed by the sync", "Daily sync"]] }, base, { cat: "tcomm" }); items.push(k); norm(); const res = !knockedList().includes(k) && /believes this is done/.test(k.confirm || ""); dropItem(k); return res })());
        [y, z, f].forEach(c => dropItem(c)); }
      // empty sections show a Bolt's Day Off scene
      const emptyCat = (typeof CATS !== "undefined" ? CATS : []).find(c => c.k !== "test" && !items.some(i => i.cat === c.k));
      if (emptyCat) { toggleEmpty(emptyCat.k); await wait(300); ok("Empty section shows a scene", !!document.querySelector(".dayoff.scene img")); }
    } catch (e) { out.push({ name: "Test run", pass: false, info: e.message }); }
    return out;
  }, CARDS);

  errors.forEach(e => results.push({ name: "No script errors", pass: false, info: e }));
  if (!errors.length) results.push({ name: "No script errors", pass: true });
  await browser.close();
  const failed = results.filter(r => !r.pass);
  results.forEach(r => console.log((r.pass ? "PASS " : "FAIL ") + r.name + (r.info ? "  (" + r.info + ")" : "")));
  console.log(failed.length ? `\n${failed.length} check(s) failed` : "\nAll checks passed");
  process.exit(failed.length ? 1 : 0);
})();
