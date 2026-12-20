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
      window.saveCard = async () => {}; window.prosNote = async () => {};
      let copied = ""; window.copyText = (t) => { copied = t; };
      window.token = async () => "x";
      curBoard = "David Tyree"; me = "David Tyree";
      items.length = 0; const KS = (typeof CATS !== "undefined" ? CATS : []).map(c => c.k).filter(k => k !== "test" && k !== "pros" && k !== "skills"); CARDS.forEach(c => { const x = JSON.parse(JSON.stringify(c)); if (!KS.includes(x.cat)) x.cat = x.src ? (KS.includes("wo") ? "wo" : KS[1]) : KS[0]; items.push(x); });
      try { norm(); } catch (e) {}
      try { closed.clear(); } catch (e) {}
      render();
      ok("Cards render", document.querySelectorAll(".row.item").length >= 2, document.querySelectorAll(".row.item").length + " rows");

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
        ok("Owner lead shows a phone copy button", !!document.querySelector('.row.item[data-rid="800000999"] .cpyph'));
        items.splice(items.findIndex(x => x.id === 800000999), 1); render();
      }
      { const pc = prosCard({ id: 4242, createdDateTime: "2026-12-01T00:00:00Z", fields: { Title: "Prop Test", Stage: "1- Initial Call", Notes: "old note\n[Dec 20 Claude] PROPOSED: 7 - They Don't Like Us | House sold." } });
        ok("Claude lead proposal waits on Bolt", pc.knocked && pc.propStage === "7 - They Don't Like Us" && pc.propWhy === "House sold.", JSON.stringify([pc.knocked, pc.propStage, pc.propWhy]));
        const pd = prosCard({ id: 4243, fields: { Title: "Prop Test 2", Notes: "[Dec 20 Claude] PROPOSED: 7 - X | y\n[Dec 20 David Tyree] APPLIED: moved to 7 - X" } });
        ok("Applied lead proposal stops waiting", !pd.knocked);
        items.push(pc); norm(); render(); await wait(200);
        ok("Lead proposal counts on Bolt", knockedList().some(x => x.id === pc.id));
        items.splice(items.indexOf(pc), 1); render(); }
      // nuclear option copies a one-at-a-time plan
      items.find(x => x.id === 1).st = "over";
      nukePlan(); await wait(600);
      ok("Nuclear Option copies a plan", /one item at a time/i.test(copied), copied.slice(0, 60));

      // Claude-closed cards wait for David's click, then Bolt's knockout round closes them
      { const c2 = { id: 990001, cat: (CATS.find(c => c.k !== "test" && c.k !== "pros") || CATS[0]).k, st: "move", prop: "TEST 9 Knock Rd", task: "Knockout test", next: "", sub: "", tl: [], notes: [] }; items.push(c2); try { closed.clear(); } catch (e) {}
        c2.st = "done"; c2.doneOn = "2026-12-21T10:00:00Z"; c2.tl = [["2026-12-21", "Closed by the sync", "Daily sync"]];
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
