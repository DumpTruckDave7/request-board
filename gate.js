/* Paragon Team Hub sign-in gate.
   Every hub page loads this first. The page stays hidden until the visitor is signed in
   with a Paragon Microsoft account (Paragon tenant only). Anyone else sees only the sign-in screen. */
(function () {
  var TENANT = "80a414b6-a310-4538-9e25-811b1446a867";
  var CLIENT = "bb724747-4f36-4706-a193-69febfd3618d";
  var REDIRECT = location.origin+(location.hostname.endsWith("github.io")?"/request-board/":"/");
  var SCOPES = ["Sites.ReadWrite.All"];
  var MSAL_URL = "https://cdn.jsdelivr.net/npm/@azure/msal-browser@2.38.3/lib/msal-browser.min.js";

  var hide = document.createElement("style");
  hide.id = "gate-hide";
  hide.textContent = "body{visibility:hidden !important}";
  (document.head || document.documentElement).appendChild(hide);

  // Inside the Microsoft sign-in popup: stay blank and let the opener finish.
  if (window.opener && /(code|error)=/.test(location.hash + location.search)) return;

  function show() { var e = document.getElementById("gate-hide"); if (e) e.remove(); }

  function screen(msg, app) {
    function draw() {
      var old = document.getElementById("gate-screen"); if (old) old.remove();
      var d = document.createElement("div");
      d.id = "gate-screen";
      d.style.cssText = "visibility:visible !important;position:fixed;inset:0;z-index:2147483647;background:#0C1C34;display:flex;align-items:center;justify-content:center;font-family:Montserrat,system-ui,sans-serif";
      d.innerHTML = '<div style="background:#fff;border-radius:16px;padding:36px 32px;max-width:380px;width:90%;text-align:center;box-shadow:0 20px 50px rgba(0,0,0,.35)">'
        + '<div style="font-size:22px;font-weight:700;color:#0C1C34;margin-bottom:6px">Paragon Team Hub</div>'
        + '<div style="font-size:14px;color:#4E5869;margin-bottom:22px">' + msg + '</div>'
        + '<button id="gate-btn" style="background:#0C1C34;color:#fff;border:0;border-radius:10px;padding:12px 22px;font-size:15px;font-weight:600;cursor:pointer">Sign in with Microsoft</button>'
        + '<div id="gate-err" style="font-size:12px;color:#8A1F11;margin-top:14px"></div></div>';
      document.body.appendChild(d);
      document.getElementById("gate-btn").onclick = function () {
        if (!app) { location.reload(); return; }
        app.loginPopup({ scopes: SCOPES, prompt: "select_account", redirectUri: REDIRECT }).then(function (r) {
          if (r && r.account && r.account.tenantId === TENANT) { location.reload(); }
          else { document.getElementById("gate-err").textContent = "That account isn't a Paragon account."; }
        }).catch(function (e) { document.getElementById("gate-err").textContent = "Sign-in didn't finish: " + (e.errorMessage || e.message || e); });
      };
    }
    if (document.body) draw(); else document.addEventListener("DOMContentLoaded", draw);
  }

  function check() {
    var app;
    try {
      app = new window.msal.PublicClientApplication({
        auth: { clientId: CLIENT, authority: "https://login.microsoftonline.com/" + TENANT, redirectUri: REDIRECT, navigateToLoginRequestUrl: false },
        cache: { cacheLocation: "localStorage", storeAuthStateInCookie: true }
      });
    } catch (e) { screen("Sign in with your Paragon Microsoft account to continue.", null); return; }
    var acct = (app.getAllAccounts() || []).filter(function (a) { return a.tenantId === TENANT; })[0];
    if (!acct) { screen("Sign in with your Paragon Microsoft account to continue.", app); return; }
    app.acquireTokenSilent({ scopes: SCOPES, account: acct, redirectUri: REDIRECT })
      .then(function () { show(); })
      .catch(function () { screen("Your sign-in expired. Sign in again to continue.", app); });
  }

  if (window.msal) { check(); return; }
  var s = document.createElement("script");
  s.src = MSAL_URL;
  s.onload = check;
  s.onerror = function () { screen("Couldn't load the sign-in. Check your connection and try again.", null); };
  (document.head || document.documentElement).appendChild(s);
})();
