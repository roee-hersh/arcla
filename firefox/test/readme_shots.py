#!/usr/bin/env python3
"""Take the README's pictures: Arcla with each of Firefox's own themes, the menu to choose one, and the
AI panel in a light and a dark space (with a made-up chat page in place of the provider's site).

  readme_shots.py BINARY [--inject] [--out DIR]     (default: docs/firefox/themes)

Everything shown is made up and served from this PC: invented sites on .example names (reserved for
examples, so nobody's), over real https with a certificate only the throwaway profile trusts. Nothing
of the browser is drawn or edited afterwards. Needs `openssl` on the PATH (Git for Windows has one).
"""
import argparse
import base64
import http.server
import os
import ssl
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from marionette import launch, close  # noqa: E402
from dev import ARCLA_PREFS, inject  # noqa: E402

WIDTH, HEIGHT = 1440, 900

STYLE = """
  :root { color-scheme: light dark; --ink: light-dark(#221d2b, #f3eff8); --soft: light-dark(#6d6478, #a9a2b5);
          --page: light-dark(#fffdfb, #17151c); --card: light-dark(#ffffff, #221f29); --line: light-dark(#ece6ee, #35303e); }
  * { box-sizing: border-box; margin: 0; }
  body { font: 16px/1.65 "Segoe UI", system-ui, sans-serif; color: var(--ink); background: var(--page); min-height: 100vh; }
  h1, h2 { font-family: Georgia, "Times New Roman", serif; font-weight: 500; letter-spacing: -.015em; line-height: 1.08; }
  .soft { color: var(--soft); }
"""

COAST = """<svg viewBox="0 0 1200 430" preserveAspectRatio="xMidYMax slice" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4b2e83"/><stop offset=".42" stop-color="#d4578f"/><stop offset=".78" stop-color="#ff9d6c"/><stop offset="1" stop-color="#ffd59a"/></linearGradient>
    <linearGradient id="sea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f79a78"/><stop offset="1" stop-color="#7b3f83"/></linearGradient>
  </defs>
  <rect width="1200" height="430" fill="url(#sky)"/>
  <circle cx="820" cy="232" r="54" fill="#fff0c9"/><circle cx="820" cy="232" r="88" fill="#fff0c9" opacity=".18"/>
  <path d="M0 236 C120 196 210 214 320 188 S520 214 640 236 Z" fill="#a24887" opacity=".75"/>
  <path d="M930 236 C1010 208 1090 214 1200 178 V236 Z" fill="#a14682"/>
  <rect y="236" width="1200" height="194" fill="url(#sea)"/>
  <g fill="#fff0c9" opacity=".6"><rect x="764" y="250" width="112" height="3" rx="1.5"/><rect x="780" y="266" width="84" height="3" rx="1.5"/><rect x="748" y="284" width="136" height="3" rx="1.5"/><rect x="792" y="304" width="62" height="3" rx="1.5"/><rect x="770" y="326" width="104" height="3" rx="1.5"/></g>
  <path d="M0 270 C140 232 250 262 360 300 S560 356 700 392 S900 430 960 430 H0 Z" fill="#4a2260"/>
  <path d="M0 334 C160 300 300 338 420 372 S620 418 700 430 H0 Z" fill="#2c153f"/>
  <g transform="translate(-60 -8)"><path d="M214 272 l8 -76 h16 l8 76 z" fill="#fff3e4"/><path d="M219 222 h22 l2 14 h-26 z" fill="#d4578f"/><rect x="221" y="182" width="18" height="15" fill="#ffd27a"/><path d="M218 182 h24 l-12 -13 z" fill="#4a2260"/></g>
  <g fill="none" stroke="#2c153f" stroke-width="3" stroke-linecap="round"><path d="M520 108 q11 -11 20 0 q9 -11 20 0"/><path d="M590 138 q8 -8 15 0 q7 -8 15 0"/><path d="M470 148 q7 -7 13 0 q6 -7 13 0"/></g>
</svg>"""

ARTICLE = f"""<style>{STYLE}
  .art svg {{ display: block; width: 100%; height: 430px; }}
  main {{ max-width: 1000px; margin: 0 auto; padding: 38px 48px 60px; display: grid; grid-template-columns: 1fr 230px; gap: 22px 64px; }}
  header {{ grid-column: 1 / -1; }}
  .kicker {{ color: #c0437f; font-size: 13px; font-weight: 600; letter-spacing: .09em; text-transform: uppercase; }}
  h1 {{ font-size: 60px; margin: 8px 0 14px; }}
  .lead {{ font: 21px/1.55 Georgia, serif; }} p + p {{ margin-top: 14px; }}
  aside {{ border-top: 2px solid var(--ink); padding-top: 12px; font-size: 14px; }} aside b {{ display: block; }} aside div {{ margin-bottom: 12px; }}
</style><div class="art">{COAST}</div><main>
  <header><div class="kicker">Walks · Issue 12</div><h1>Autumn on the Coast</h1><div class="soft">Three days, one lighthouse and no hurry at all.</div></header>
  <div><p class="lead">The path starts behind the old harbour, where the wind arrives before the view does.</p>
  <p>By four the light has turned to copper and the headlands sit one behind another, like torn paper. This is the hour to be on the upper trail, with the sea on your left and the whole evening ahead.</p></div>
  <aside><div><b>Distance</b><span class="soft">31 km in three days</span></div><div><b>Best light</b><span class="soft">The last hour before sunset</span></div></aside>
</main>"""


def card(title, sub, art, tag, colour):
    return (f"<div class='card'><div class='pic' style='background:{art}'></div><div class='body'><span class='tag' style='--t:{colour}'>{tag}</span>"
            f"<b>{title}</b><div class='soft'>{sub}</div></div></div>")


BOARD = f"""<style>{STYLE}
  body {{ padding: 44px 52px; background: light-dark(#fbfaf9, #17151c); }}
  .top {{ display: flex; align-items: end; justify-content: space-between; margin-bottom: 30px; }} h1 {{ font-size: 44px; }}
  .who {{ display: flex; }} .who i {{ width: 36px; height: 36px; border-radius: 50%; margin-left: -8px; border: 3px solid var(--page); }}
  .cols {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 26px; }}
  h2 {{ font: 600 14px/1 "Segoe UI", sans-serif; letter-spacing: 0; margin-bottom: 14px; display: flex; justify-content: space-between; }}
  .card {{ background: var(--card); border: 1px solid var(--line); border-radius: 14px; overflow: hidden; margin-bottom: 16px; box-shadow: 0 1px 2px rgba(30,20,50,.04); }}
  .pic {{ height: 128px; }} .body {{ padding: 14px 16px 16px; font-size: 14px; line-height: 1.45; }} .body b {{ display: block; font-size: 15.5px; margin: 8px 0 2px; }}
  .tag {{ font-size: 12px; font-weight: 600; color: var(--t); background: color-mix(in srgb, var(--t) 13%, transparent); border-radius: 20px; padding: 3px 10px; }}
</style><div class="top"><div><div class="soft">Lantern Studio</div><h1>Spring collection</h1></div>
  <div class="who"><i style="background:#f2a65a"></i><i style="background:#5b8def"></i><i style="background:#c86bb1"></i><i style="background:#4fb08a"></i></div></div>
<div class="cols">
  <div><h2>Ideas <span class="soft">2</span></h2>
    {card("Paper lamp, folded", "Try it in rice paper first", "radial-gradient(circle at 50% 46%, #fff6d8 0 17%, #ffc56b 18% 34%, #f2884b 35% 100%)", "Lighting", "#b65a14")}
    {card("Low tide stool", "Two sizes, one curve", "linear-gradient(160deg, #bfe3e0 0 45%, #3f9c9c 45% 70%, #1f5d66 70%)", "Furniture", "#1f7a7a")}</div>
  <div><h2>In progress <span class="soft">2</span></h2>
    {card("Orchard print", "Third proof is nearly right", "radial-gradient(circle at 24% 60%, #e4572e 0 13%, transparent 14%), radial-gradient(circle at 52% 34%, #f3a712 0 12%, transparent 13%), radial-gradient(circle at 78% 64%, #a8323e 0 14%, transparent 15%), #f7ead2", "Textiles", "#a8323e")}
    {card("Evening blue glaze", "Kiln test on Thursday", "conic-gradient(from 210deg at 50% 120%, #0e2a56, #2f6fc4, #9ed0f5, #2f6fc4, #0e2a56)", "Ceramics", "#2a62ad")}</div>
  <div><h2>Ready <span class="soft">2</span></h2>
    {card("Harbour vase", "Photographed, text approved", "linear-gradient(115deg, #f7d6e0 0 38%, #e27396 38% 62%, #7b2d5b 62%)", "Ceramics", "#9c3a70")}
    {card("Meadow blanket", "Ships with the first order", "repeating-linear-gradient(90deg, #dfe8c5 0 24px, #9fba6b 24px 48px, #5f8a4c 48px 72px)", "Textiles", "#4c7a3b")}</div>
</div>"""

PALETTE = f"""<style>{STYLE}
  body {{ padding: 36px 34px; }} h1 {{ font-size: 40px; margin-bottom: 4px; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; grid-auto-rows: 112px; gap: 12px; margin-top: 24px; }}
  .grid div {{ border-radius: 16px; padding: 12px 14px; color: #fff; font-size: 13px; font-weight: 600; display: flex; align-items: end; }}
  .tall {{ grid-row: span 2; }} .wide {{ grid-column: span 2; }}
</style><h1>Northern night</h1><div class="soft">Colour study, seven swatches</div>
<div class="grid">
  <div class="tall" style="background:radial-gradient(90% 60% at 30% 20%, #5cf2c2, transparent 70%), radial-gradient(80% 60% at 80% 40%, #7a6cff, transparent 70%), #0d1b3d">Aurora</div>
  <div style="background:#2d6cdf">Fjord</div><div style="background:#8f5bd6">Heather</div>
  <div class="wide" style="background:linear-gradient(90deg, #0fb5ae, #2d6cdf 45%, #8f5bd6 75%, #e0619a)">Dusk to dawn</div>
  <div style="background:#e0619a">Lichen pink</div><div class="tall" style="background:radial-gradient(circle at 60% 34%, #fff2c4 0 15%, transparent 16%), linear-gradient(#16264f, #4a3c86 60%, #b65c98)">Moonrise</div>
  <div style="background:#0c8f88">Deep moss</div>
</div>"""

NOTES = f"""<style>{STYLE}
  body {{ padding: 36px 40px; }} h1 {{ font-size: 40px; margin-bottom: 4px; }} h2 {{ font-size: 23px; margin: 30px 0 10px; }}
  ul {{ list-style: none; padding: 0; }} li {{ padding: 10px 0; border-bottom: 1px solid var(--line); display: flex; gap: 12px; align-items: center; }}
  li i {{ flex: none; width: 19px; height: 19px; border-radius: 6px; border: 2px solid var(--soft); }}
  li.done {{ color: var(--soft); text-decoration: line-through; }} li.done i {{ background: #18b8a6 center / 13px no-repeat url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 12' fill='none' stroke='white' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M2.5 6.4 5 8.8l4.6-5.4'/%3E%3C/svg%3E"); border-color: #18b8a6; }}
  blockquote {{ margin-top: 30px; border-left: 3px solid #8f5bd6; padding: 2px 0 2px 18px; font: 20px/1.5 Georgia, serif; }}
</style><h1>Poster notes</h1><div class="soft">For the winter exhibition</div>
<h2>To do</h2><ul><li class="done"><i></i>Collect night photographs</li><li class="done"><i></i>Pick seven colours</li><li><i></i>Test the moonrise gradient in print</li><li><i></i>Choose a typeface with a quiet “g”</li><li><i></i>Send the first proof</li></ul>
<blockquote>Keep the sky dark. Let one colour do the talking.</blockquote>"""


# A made-up chat page in the AI panel, standing in for the provider's own site (no real AI site is opened).
CHAT = """<style>
  :root { color-scheme: light dark; } * { box-sizing: border-box; margin: 0; }
  body { font: 15px/1.6 "Segoe UI", system-ui, sans-serif; color: light-dark(#2b2925, #ecebe6); background: light-dark(#faf9f5, #262624);
         height: 100vh; display: flex; flex-direction: column; }
  header { display: flex; align-items: center; gap: 8px; padding: 10px 16px; font-size: 13px; color: light-dark(#5e5c57, #b8b6af); }
  header b { font-weight: 600; color: inherit; } header span { margin-left: auto; padding: 3px 10px; border-radius: 8px;
         border: 1px solid light-dark(#e3e0d8, #3d3c39); }
  main { flex: 1; overflow: hidden; padding: 8px 18px; display: flex; flex-direction: column; gap: 18px; }
  .me { align-self: flex-end; max-width: 82%; background: light-dark(#f0eee6, #141413); padding: 9px 14px; border-radius: 16px; }
  .ai { font-family: Georgia, "DejaVu Serif", serif; font-size: 16px; line-height: 1.6; }
  .ai h3 { font-size: 17px; margin-bottom: 6px; } .ai ul { padding-left: 20px; } .ai li { margin-bottom: 6px; }
  .tools { display: flex; gap: 14px; margin-top: 8px; font: 12px "Segoe UI", system-ui, sans-serif; color: light-dark(#8a877f, #8f8d86); }
  .box { margin: 8px 12px 12px; border: 1px solid light-dark(#e3e0d8, #3d3c39); border-radius: 18px; padding: 12px 12px 10px 16px;
         background: light-dark(#fff, #30302e); box-shadow: 0 2px 8px light-dark(rgba(0,0,0,.04), rgba(0,0,0,.25)); }
  .box p { color: light-dark(#8a877f, #8f8d86); } .row { display: flex; align-items: center; gap: 8px; margin-top: 14px; font-size: 13px;
         color: light-dark(#5e5c57, #b8b6af); }
  .plus { width: 30px; height: 30px; border-radius: 8px; border: 1px solid light-dark(#e3e0d8, #3d3c39); display: grid; place-items: center; }
  .send { margin-left: auto; width: 30px; height: 30px; border-radius: 8px; background: #c96442; color: #fff; display: grid; place-items: center; }
</style>
<header><b>Coastal walk</b><span>Share</span></header>
<main>
<div class="me">Summarize this page</div>
<div class="ai"><h3>Autumn on the Coast</h3><ul>
  <li>A three-day, 31 km coastal walk that starts behind the old harbour.</li>
  <li>The best light is the last hour before sunset, from the upper trail.</li>
  <li>The headlands, the lighthouse and an unhurried pace are the point of it.</li>
</ul><div class="tools">Copy &nbsp; Retry</div></div>
<div class="me">Is it doable with children?</div>
<div class="ai">Yes, if you split it differently: the middle day is the long one, so walk it in two halves and stay at the lighthouse in between.</div>
</main>
<div class="box"><p>Reply…</p><div class="row"><div class="plus">+</div>Model ▾<div class="send">↑</div></div></div>"""


def icon(colour, shape):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="8" fill="{colour}"/>'
            f'<g fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">{shape}</g></svg>')


# host: (title, icon, page)
SITES = {
    "post.example": ("Post", icon("#3b7de0", '<rect x="7" y="9.5" width="18" height="13" rx="2.5"/><path d="m8 11.5 8 6 8-6"/>'), ""),
    "days.example": ("Days", icon("#e2574c", '<rect x="8" y="9" width="16" height="15" rx="3"/><path d="M8 14h16M12 6.5V11M20 6.5V11"/>'), ""),
    "tunes.example": ("Tunes", icon("#8a4fd3", '<path d="M13 22V9.5l10-2V20"/><circle cx="10.6" cy="22" r="2.4"/><circle cx="20.6" cy="20" r="2.4"/>'), ""),
    "maps.example": ("Maps", icon("#2f9e6e", '<path d="M16 25s7-6.4 7-11.6a7 7 0 0 0-14 0C9 18.600 16 25 16 25z"/><circle cx="16" cy="13.500" r="2.300"/>'), ""),
    "reading.example": ("Reading list", icon("#d9822b", '<path d="M16 10c-2.500-1.800-5.500-2-8-1.500v13c2.500-.5 5.500-.3 8 1.500 2.500-1.800 5.500-2 8-1.500v-13c-2.500-.5-5.500-.3-8 1.500zM16 10v13"/>'), ""),
    "studio.example": ("Spring collection", icon("#1f8a8a", '<rect x="8" y="8" width="6.500" height="16" rx="1.500"/><rect x="17.500" y="8" width="6.500" height="10" rx="1.500"/>'), BOARD),
    "glaze.example": ("Glaze recipes", icon("#2a62ad", '<path d="M12 7h8M13 7v5c-3 1.500-4.500 4-4.500 7 0 3.500 3 5.500 7.500 5.500s7.500-2 7.500-5.500c0-3-1.500-5.500-4.500-7V7"/>'), ""),
    "fieldnotes.example": ("Autumn on the Coast", icon("#c0437f", '<path d="M6.500 23l6.500-11 4.500 7 2.500-3.500 5.500 7.500z"/><circle cx="22" cy="9.500" r="2"/>'), ARTICLE),
    "palette.example": ("Northern night", icon("#4a3c86", '<circle cx="12.500" cy="13" r="4.500"/><circle cx="19.500" cy="13" r="4.500"/><circle cx="16" cy="19" r="4.500"/>'), PALETTE),
    "notes.example": ("Poster notes", icon("#18a596", '<path d="M10 7.500h9l4 4v13H10zM13.500 15h6M13.500 19h6"/>'), NOTES),
    "chat.example": ("Chat", icon("#7b6f63", '<path d="M8 9h16v10h-9l-5 4v-4H8z"/>'), CHAT),
    "kitchen.example": ("Tomato soup for six", icon("#d64545", '<path d="M7 14h18c0 6-3.500 9.500-9 9.500S7 20 7 14zM12 10c0-1.500 1.500-1.500 1.500-3M17 10c0-1.500 1.500-1.500 1.500-3"/>'), ""),
}


class Pages(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        title, svg, page = SITES.get((self.headers.get("Host") or "").split(":")[0], ("", "", None))
        if page is None:
            self.send_error(404)
            return
        if self.path == "/icon.svg":
            body, kind = svg, "image/svg+xml"
        else:
            body = (f"<!doctype html><html lang=en><meta charset=utf-8><meta name=color-scheme content='light dark'><title>{title}</title>"
                    f"<link rel=icon type='image/svg+xml' href='/icon.svg'>{page or f'<style>{STYLE} body {{ padding: 60px }}</style><h1>{title}</h1>'}")
            kind = "text/html; charset=utf-8"
        body = body.encode()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def certificates(folder):
    """A certificate authority for this run only, and a certificate from it for the made-up sites."""
    def openssl(*args):
        subprocess.run(["openssl", *args], cwd=folder, check=True, capture_output=True, env={**os.environ, "MSYS_NO_PATHCONV": "1"})

    with open(os.path.join(folder, "ca.cnf"), "w") as f:
        f.write("[req]\ndistinguished_name=dn\nx509_extensions=ca\nprompt=no\n[dn]\nCN=Arcla README pictures\n"
                "[ca]\nbasicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\n")
    with open(os.path.join(folder, "site.cnf"), "w") as f:
        f.write("[req]\ndistinguished_name=dn\nprompt=no\n[dn]\nCN=made-up sites\n")
    with open(os.path.join(folder, "site.ext"), "w") as f:
        f.write("basicConstraints=CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nsubjectAltName="
                + ",".join("DNS:" + host for host in SITES) + "\n")
    for name in ("ca", "site"):
        openssl("ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", f"{name}.key")
    openssl("req", "-x509", "-new", "-sha256", "-key", "ca.key", "-days", "2", "-config", "ca.cnf", "-out", "ca.crt")
    openssl("req", "-new", "-sha256", "-key", "site.key", "-config", "site.cnf", "-out", "site.csr")
    openssl("x509", "-req", "-sha256", "-in", "site.csr", "-CA", "ca.crt", "-CAkey", "ca.key", "-CAcreateserial", "-days", "2",
            "-extfile", "site.ext", "-out", "site.crt")
    with open(os.path.join(folder, "ca.crt")) as f:
        authority = "".join(line.strip() for line in f if "-----" not in line)
    base64.b64decode(authority)  # it is what it should be
    return authority


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binary")
    ap.add_argument("--inject", action="store_true")
    ap.add_argument("--out", default=os.path.join(HERE, "..", "..", "docs", "firefox", "themes"))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="arcla-readme-") as folder:
        authority = certificates(folder)
        # https's own port, so that no address shows a number (another one if it is taken).
        try:
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 443), Pages)
        except OSError:
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Pages)
            print("port 443 is taken: the label in a split view will show a port", flush=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(os.path.join(folder, "site.crt"), os.path.join(folder, "site.key"))
        server.socket = context.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        port = server.server_port

        prefs = dict(ARCLA_PREFS) if args.inject else {}
        prefs["network.dns.localDomains"] = ",".join(SITES)  # the made-up sites are this PC, and nothing else
        prefs["network.trr.mode"] = 5
        prefs["layout.css.devPixelsPerPx"] = "1.5"  # sharp on any screen
        proc, m, profile = launch(args.binary, prefs=prefs, width=WIDTH, height=HEIGHT)
        try:
            m.chrome()
            m.wait("return window.gBrowserInit?.delayedStartupFinished", what="startup")
            if args.inject:
                inject(m)
            m.wait("return window.Arcla?._ready && Arcla.installedThemes", what="Arcla and the installed themes")
            m.js("""
              Cc["@mozilla.org/security/x509certdb;1"].getService(Ci.nsIX509CertDB).addCertFromBase64(arguments[0], "C,,");
              document.documentElement.removeAttribute("remotecontrol");
              window.resizeTo(arguments[1], arguments[2]);
            """, authority, WIDTH, HEIGHT)
            time.sleep(1)

            hosts = [h for h in SITES if h != "chat.example"]  # opened in the AI panel, not as a tab
            m.js("window._first = gBrowser.selectedTab")
            for host in hosts:
                m.js("gBrowser.selectedTab = gBrowser.addTrustedTab(arguments[0])", f"https://{host}:{port}/")
                m.wait("return gBrowser.selectedTab.label == arguments[0] && gBrowser.selectedTab.hasAttribute('image') && !gBrowser.selectedTab.hasAttribute('busy')",
                       SITES[host][0], what=f"{host} and its icon")
            m.js("""
              const tab = label => gBrowser.tabs.find(t => t.label == label);
              if (window._first.isConnected) gBrowser.removeTab(window._first, { animate: false });
              for (const l of ["Post", "Days", "Tunes", "Maps"]) gBrowser.pinTab(tab(l));
              Arcla.setPinned(tab("Reading list"), true);
              const group = gBrowser.addTabGroup([tab("Spring collection"), tab("Glaze recipes")], { label: "Studio", color: "grey", insertBefore: tab("Reading list") });
              group.collapsed = false;
              for (const p of document.querySelectorAll("panel")) if (p.state == "open") p.hidePopup();
              Arcla.applySpace();
            """)

            def show(label, theme, name):
                m.js("""
                  const [label, id] = arguments;
                  Arcla.setSpaceTheme(Arcla.activeSpace, id ? Arcla.installedThemes.find(t => t.id == id) : null);
                  gBrowser.selectedTab = gBrowser.tabs.find(t => t.label == label);
                """, label, theme)
                time.sleep(1.2)
                host = next(h for h, site in SITES.items() if site[0] == label)
                pill = m.js("return document.getElementById('urlbar').getAttribute('arcla-pill')")
                assert pill == host, f"the address pill says {pill!r}, expected {host!r}"
                got = m.js("return Arcla.activeSpace.theme?.id || ''")
                assert got == theme, f"the theme is {got!r}, expected {theme!r}"
                m.js("""
                  gURLBar.blur(); gBrowser.selectedBrowser.focus();
                  window.synthesizeMouseEvent("mousemove", window.innerWidth - 60, window.innerHeight - 60, {}, {});
                """)
                time.sleep(0.6)
                if name:
                    save(name)

            def save(name):
                path = os.path.join(args.out, name + ".png")
                m.screenshot(path)
                print(f"{name}.png: {os.path.getsize(path) // 1024} KB, window",
                      m.js("return [window.innerWidth, window.innerHeight, window.devicePixelRatio]"), flush=True)

            show("Autumn on the Coast", "firefox-alpenglow@mozilla.org", "alpenglow")

            # The AI panel beside the same page, with a made-up chat page in place of the provider's.
            m.js("""
              Services.prefs.setStringPref("arcla.ai.urls", JSON.stringify({ claude: arguments[0] }));
              Arcla.aiToggle(true);
              Arcla.aiChoose("claude");
            """, f"https://chat.example:{port}/")
            m.wait("return Arcla.aiCurrent()?.contentTitle == 'Chat'", what="the chat page in the AI panel")
            m.wait("return !Arcla.aiWelcome.hidden", what="the AI panel's start screen")
            show("Autumn on the Coast", "firefox-alpenglow@mozilla.org", "ai-panel")
            m.js("Arcla.aiToggle(false)")
            show("Spring collection", "firefox-compact-light@mozilla.org", "light")

            # The menu to choose a theme, over Alpenglow.
            show("Autumn on the Coast", "firefox-alpenglow@mozilla.org", None)
            m.js("Arcla.openEditor(document.getElementById('arcla-space-more')); Arcla.refreshThemes()")
            m.wait("return Arcla.editor.matches(':popover-open') && Arcla.editor.querySelectorAll('[data-theme]').length == 3", what="the space menu with three themes")
            m.js("window.getSelection()?.removeAllRanges(); document.activeElement?.blur()")
            time.sleep(0.8)
            save("choose-a-theme")
            m.js("Arcla.editor.hidePopover()")

            # Dark, with two pages side by side.
            m.js("""
              const tab = label => gBrowser.tabs.find(t => t.label == label);
              gBrowser.addTabSplitView([tab("Northern night"), tab("Poster notes")], { insertBefore: tab("Northern night") });
            """)
            show("Northern night", "firefox-compact-dark@mozilla.org", "dark")

            # The AI panel in a dark space, in a conversation (the made-up chat page, past the start screen).
            show("Autumn on the Coast", "firefox-compact-dark@mozilla.org", None)
            m.js("""
              Arcla.aiToggle(true);
              Arcla.aiBrowsers.get(Arcla.activeId).welcome = false;
              Arcla.aiUpdateWelcome();
            """)
            m.wait("return Arcla.aiWelcome.hidden && Arcla.aiCurrent()?.contentTitle == 'Chat'", what="the conversation")
            show("Autumn on the Coast", "firefox-compact-dark@mozilla.org", "ai-panel-dark")
        finally:
            close(proc, m, profile)
            server.shutdown()


if __name__ == "__main__":
    main()
