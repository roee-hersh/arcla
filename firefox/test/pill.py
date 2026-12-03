"""The address pill tells the truth about where you are.

  python firefox/test/pill.py <browser> [--inject] [--out DIR]

Arcla hides Firefox's own address and security icons while the address is not being edited, so what
the pill says is all there is. This drives real pages into the states a site could use to look like
another one, or that Firefox warns about, and reads what the pill says:

  - a page that opens about:blank (also about:blank#x and about:blank?x) and fills it in;
  - an https page with a valid certificate, with one the user accepted, with none accepted (Firefox's
    error page), with content that loads without https, and one that cannot be reached;
  - a sign-in prompt of another site, before its page is there.

Every site is a server on this PC: the names are made up and pointed at 127.0.0.1 with a preference.
The certificates are made with openssl in a temporary folder for this run only; the authority that
signs the valid one is trusted only in the test's throwaway profile. No request leaves the PC.
"""
import argparse
import base64
import html
import http.server
import json
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402

GOOD, BAD, PLAIN, OTHER, LOGIN = "good.example", "bad.example", "plain.example", "images.example", "login.example"
NAMES = [GOOD, BAD, PLAIN, OTHER, LOGIN]
FAKE = "accounts.google.com"  # only ever a title


def find_openssl():
    found = shutil.which("openssl")
    for path in (found, r"C:\Program Files\Git\usr\bin\openssl.exe", r"C:\Program Files\Git\mingw64\bin\openssl.exe"):
        if path and os.path.isfile(path):
            return path
    sys.exit("pill.py needs openssl (on Windows it comes with Git) to make its certificates")


def make_certificates(folder):
    """An authority, a certificate it signed for GOOD, and a self-signed one for BAD."""
    openssl = find_openssl()
    # openssl looks for a settings file that may not be there; this one has all it needs.
    conf = os.path.join(folder, "openssl.cnf")
    with open(conf, "w") as f:
        f.write("[req]\ndistinguished_name=dn\n[dn]\n"
                "[ca]\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign\nsubjectKeyIdentifier=hash\n"
                f"[good]\nbasicConstraints=CA:FALSE\nsubjectAltName=DNS:{GOOD}\nextendedKeyUsage=serverAuth\n"
                f"[bad]\nbasicConstraints=CA:FALSE\nsubjectAltName=DNS:{BAD}\nextendedKeyUsage=serverAuth\n")

    def run(*args):
        done = subprocess.run([openssl, *args], cwd=folder, capture_output=True, text=True,
                              env=dict(os.environ, OPENSSL_CONF=conf))
        if done.returncode:
            raise RuntimeError(f"openssl {args[0]}: {done.stderr}")

    new = ["-newkey", "rsa:2048", "-nodes", "-sha256", "-config", "openssl.cnf"]
    run("req", "-x509", *new, "-days", "2", "-subj", "/CN=Arcla test authority", "-extensions", "ca",
        "-keyout", "ca.key", "-out", "ca.pem")
    run("req", *new, "-subj", f"/CN={GOOD}", "-keyout", "good.key", "-out", "good.csr")
    run("x509", "-req", "-in", "good.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-set_serial", "2", "-sha256",
        "-days", "2", "-extfile", "openssl.cnf", "-extensions", "good", "-out", "good.pem")
    run("req", "-x509", *new, "-days", "2", "-subj", f"/CN={BAD}", "-extensions", "bad",
        "-keyout", "bad.key", "-out", "bad.pem")

    def der64(name):
        with open(os.path.join(folder, name)) as f:
            return base64.b64encode(ssl.PEM_cert_to_DER_cert(f.read())).decode()

    return der64("ca.pem"), der64("bad.pem")


class Site(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        path, _, query = self.path.partition("?")
        if path == "/auth":
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="Sign in"')
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path == "/picture.svg":
            return self.answer(b"<svg xmlns='http://www.w3.org/2000/svg' width='9' height='9'><path d='M0 0h9v9H0z'/></svg>", "image/svg+xml")
        if path == "/favicon.ico":
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        # What a page does is in its address, and its own script does it.
        do = {k: v[0] for k, v in urllib.parse.parse_qs(query).items()}
        script = ""
        if "open" in do:
            script = """
              const w = window.open(%s);
              setTimeout(() => {
                if (%s) w.location.hash = "x";
                w.document.title = %s;
                w.document.body.innerHTML = "<h1>Sign in</h1>";
                document.title = "filled " + w.location.href;
              }, 800);""" % (json.dumps(do["open"]), json.dumps("hash" in do), json.dumps(FAKE))
        if "picture" in do:
            script = """
              setTimeout(() => { const i = new Image(); i.src = %s; document.body.append(i); }, 4000);""" % json.dumps(do["picture"])
        title = html.escape(do.get("title", f"{host} page"))
        self.answer(f"<!doctype html><meta charset=utf-8><title>{title}</title><body><h1>{host}{path}</h1><script>{script}</script>".encode())

    def answer(self, body, ctype="text/html; charset=utf-8"):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class QuietServer(http.server.ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        pass  # the browser breaking off a connection with a certificate it refuses


def serve(cert=None, key=None):
    server = QuietServer(("127.0.0.1", 0), Site)
    if cert:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server.server_port


# What the window says now. `drawn` is the text the pill really shows.
PILL = """
  const tab = gBrowser.selectedTab;
  return { pill: document.getElementById('urlbar').getAttribute('arcla-pill'),
           drawn: getComputedStyle(document.getElementById('urlbar-container'), '::before').content,
           empty: document.documentElement.hasAttribute('arcla-pill-empty'),
           bar: document.documentElement.getAttribute('arcla-cmd'), row: !tab.hasAttribute('arcla-blank'),
           label: tab.label, uri: gBrowser.currentURI.spec, state: gBrowser.securityUI?.state };
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    certs = tempfile.mkdtemp(prefix="arcla-certs-")
    problems = []
    current = {"step": ""}

    def step(name):
        current["step"] = name
        print("step.", name, flush=True)

    def check(ok, text):
        if not ok:
            print("   PROBLEM:", text, flush=True)
            problems.append(f"{current['step']}: {text}")

    proc = m = profile = None
    try:
        ca, bad_cert = make_certificates(certs)
        at = lambda name: os.path.join(certs, name)  # noqa: E731
        plain = serve()
        good = serve(at("good.pem"), at("good.key"))
        bad = serve(at("bad.pem"), at("bad.key"))
        prefs = dict(ARCLA_PREFS) if args.inject else {}
        prefs.update({
            "network.dns.localDomains": ",".join(NAMES),
            "network.proxy.type": 0,
            "dom.security.https_first": False,
            "dom.security.https_only_mode": False,
            # Pictures without https load as they are, not over https instead.
            "security.mixed_content.upgrade_display_content": False,
            "dom.disable_open_during_load": False,
            "security.OCSP.enabled": 0,
        })
        proc, m, profile = launch(args.binary, prefs=prefs)
        m.chrome()
        m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
        if args.inject:
            inject(m)
        m.wait("return window.Arcla?._ready", what="Arcla interface")
        m.js("""
          Cc["@mozilla.org/security/x509certdb;1"].getService(Ci.nsIX509CertDB).addCertFromBase64(arguments[0], "CTu,,");
        """, ca)
        G, B, P = f"https://{GOOD}:{good}", f"https://{BAD}:{bad}", f"http://{PLAIN}:{plain}"

        def open_tab(url):
            m.js("gBrowser.selectedTab = gBrowser.addTrustedTab(arguments[0]); gBrowser.selectedBrowser.focus();", url)

        def loaded(what):
            m.wait("return !gBrowser.selectedTab.hasAttribute('busy') && !gBrowser.selectedBrowser.webProgress.isLoadingDocument"
                   " && gBrowser.currentURI.spec != 'about:blank'", what=what)
            time.sleep(0.6)

        def load(url):
            m.js("""
              gBrowser.selectedBrowser.fixupAndLoadURIString(arguments[0], { triggeringPrincipal: Services.scriptSecurityManager.getSystemPrincipal() });
            """, url)
            m.wait("return gBrowser.currentURI.spec.startsWith(arguments[0])", url, what=url)
            loaded(url)

        def expect(text, what):
            """The pill settles on `text` (it may first change from what the last page left)."""
            deadline = time.time() + 6
            while True:
                now = m.js(PILL)
                if now["pill"] == text or time.time() > deadline:
                    break
                time.sleep(0.2)
            time.sleep(0.5)
            now = m.js(PILL)
            check(now["pill"] == text and (not text or text in now["drawn"]), f"{what}: the pill should say {text!r}: {now}")
            return now

        # ------------------------------------------------------------ Firefox's own pages and new tabs
        step("A new tab is empty, with the bar in the middle; a Firefox page shows its address, not a title")
        m.js("document.getElementById('cmd_newNavigatorTab').doCommand()")
        m.wait("return gURLBar.focused", what="the bar of a new tab")
        now = expect("", "a new tab")
        check(now["empty"] and now["bar"] == "center" and not now["row"], f"a new tab is not an empty one: {now}")
        m.js("gURLBar.handleRevert(); gURLBar.blur()")
        open_tab("about:preferences#privacy")
        loaded("Settings")
        expect("about:preferences", "Settings")

        # ------------------------------------------------------------ a page that fills in about:blank
        for name, address in (("about:blank, then #x", "about:blank"), ("about:blank?x", "about:blank?x"),
                              ("about:blank#x", "about:blank#x"), ("plain about:blank", "about:blank")):
            step(f"A page opens {name} and fills it in under another site's name")
            before = m.js("return gBrowser.tabs.length")
            open_tab(f"{P}/opener?" + urllib.parse.urlencode({"open": address, **({"hash": "1"} if name.endswith("then #x") else {})}))
            filled = m.wait("return gBrowser.tabs.find(t => t.label.startsWith('filled '))?.label", what="the opener filling the page in")
            check(m.js("return gBrowser.tabs.length") == before + 2, "the page was not opened in a tab of its own")
            # Past the moments at which Arcla looks again whether a tab is blank (300 and 1500 ms).
            time.sleep(2)
            m.wait("return gBrowser.tabs.some(t => t.label == arguments[0])", FAKE, what="the title the page chose")
            m.js("gBrowser.selectedTab = gBrowser.tabs.find(t => t.label == arguments[0])", FAKE)
            now = expect("about:blank", f"{name} ({filled})")
            check(FAKE not in now["drawn"], f"{name}: the pill shows the title the page chose: {now}")
            check(now["row"] and now["bar"] == "anchored" and not now["empty"],
                  f"{name}: the page is treated as an empty tab: {now}")
            if name == "plain about:blank":
                m.screenshot(os.path.join(args.out, "pill-about-blank.png"))
            m.js("""
              const opened = gBrowser.selectedTab;
              gBrowser.selectedTab = gBrowser.tabs.find(t => t.label.startsWith('filled '));
              gBrowser.removeTab(opened, { animate: false });
              gBrowser.removeTab(gBrowser.selectedTab, { animate: false });
            """)
            time.sleep(0.6)

        # ------------------------------------------------------------ certificates and mixed content
        step("https with a valid certificate shows the site alone; http says Not secure")
        open_tab(f"{G}/")
        loaded("the good site")
        now = expect(GOOD, "a valid certificate")
        check(now["state"] & 2, f"the test's good site is not secure for Firefox: {now}")  # STATE_IS_SECURE
        load(f"{P}/")
        expect(f"Not secure · {PLAIN}", "http")

        step("Content without https that loads after the page: Not secure, until another page is there")
        load(f"{G}/mixed?" + urllib.parse.urlencode({"picture": f"http://{OTHER}:{plain}/picture.svg"}))
        expect(GOOD, "before the picture")
        now = expect(f"Not secure · {GOOD}", "after a picture without https")
        check(now["state"] & 1, f"Firefox does not call the page broken: {now}")  # STATE_IS_BROKEN
        m.js("window.__mixed = gBrowser.selectedTab")  # (not its number in the list: a new tab goes above it)
        open_tab(f"{G}/clean")
        loaded("a clean page in another tab")
        expect(GOOD, "another tab")
        m.js("gBrowser.selectedTab = window.__mixed")
        expect(f"Not secure · {GOOD}", "back on the tab with the picture")
        load(f"{G}/clean")
        expect(GOOD, "a clean page in the same tab")

        step("A certificate that is not trusted: Not secure on Firefox's error page and after it is accepted")
        load(f"{B}/")
        expect(f"Not secure · {BAD}", "the error page")
        m.js("""
          const cert = Cc["@mozilla.org/security/x509certdb;1"].getService(Ci.nsIX509CertDB).constructX509FromBase64(arguments[0]);
          Cc["@mozilla.org/security/certoverride;1"].getService(Ci.nsICertOverrideService)
            .rememberValidityOverride(arguments[1], arguments[2], {}, cert, true);
        """, bad_cert, BAD, bad)
        load(f"{B}/accepted")
        m.wait("return gBrowser.selectedTab.label == arguments[0]", f"{BAD} page", what="the page behind the accepted certificate")
        expect(f"Not secure · {BAD}", "an accepted certificate")
        m.screenshot(os.path.join(args.out, "pill-accepted-certificate.png"))
        load(f"{G}/")
        expect(GOOD, "a good page after it")

        step("An https site that cannot be reached is not called Not secure")
        probe = http.server.HTTPServer(("127.0.0.1", 0), Site)
        closed = probe.server_port
        probe.server_close()
        load(f"https://{GOOD}:{closed}/")
        expect(GOOD, "a site that cannot be reached")
        load(f"{G}/")
        expect(GOOD, "a good page after it")

        # ------------------------------------------------------------ a sign-in prompt of another site
        for same in (False, True):
            step("Another site's sign-in prompt: the pill says whose it is"
                 + (", also when the tab already has the name Firefox gives it" if same else "") + "; afterwards the page's site again")
            target = f"http://{LOGIN}:{plain}/auth"
            name = m.js("""
              const { BrowserUtils } = ChromeUtils.importESModule("resource://gre/modules/BrowserUtils.sys.mjs");
              return BrowserUtils.formatURIForDisplay(Services.io.newURI(arguments[0]));
            """, target)
            load(f"{P}/before?" + urllib.parse.urlencode({"title": name if same else "A page"}))
            m.wait("return gBrowser.selectedTab.label == arguments[0]", name if same else "A page", what="the page's title")
            expect(f"Not secure · {PLAIN}", "before the prompt")
            # All in one script: the driver closes a prompt it finds open between two of them.
            seen = m.js_async("""
              const [target, done] = arguments;
              const browser = gBrowser.selectedBrowser;
              const pill = () => document.getElementById('urlbar').getAttribute('arcla-pill');
              const wait = async (test, ms = 8000) => {
                for (const end = Date.now() + ms; Date.now() < end; await new Promise(r => setTimeout(r, 50))) {
                  if (test()) return true;
                }
                return false;
              };
              (async () => {
                const out = { before: pill() };
                browser.fixupAndLoadURIString(target, { triggeringPrincipal: browser.contentPrincipal });
                out.prompted = await wait(() => browser.currentAuthPromptURI);
                await new Promise(r => setTimeout(r, 700));
                out.during = pill();
                out.label = gBrowser.selectedTab.label;
                gBrowser.getTabDialogBox(browser).abortAllDialogs();
                out.closed = await wait(() => !browser.currentAuthPromptURI);
                await new Promise(r => setTimeout(r, 1200));
                out.after = pill();
                out.address = browser.currentURI.spec;
                return out;
              })().then(done, e => done({ error: String(e) }));
            """, target)
            check(seen.get("prompted") and seen.get("closed"), f"no sign-in prompt of another site came up and closed: {seen}")
            check(seen.get("before") == f"Not secure · {PLAIN}", f"before the prompt: {seen}")
            check(seen.get("during") == f"Not secure · {LOGIN}", f"during the prompt: {seen}")
            host = LOGIN if LOGIN in seen.get("address", "") else PLAIN
            check(seen.get("after") == f"Not secure · {host}", f"after the prompt: {seen}")
            load(f"{P}/next")

        errors = m.js("return window._arclaErrors || []")
        check(not errors, f"script errors: {errors}")
    finally:
        if proc:
            close(proc, m, profile)
        shutil.rmtree(certs, ignore_errors=True)

    if problems:
        print(f"\n{len(problems)} problem(s):")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print(f"pill check passed; screenshots in {args.out}")


if __name__ == "__main__":
    main()
