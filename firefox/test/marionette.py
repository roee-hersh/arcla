"""A minimal Marionette client: enough to drive the browser's own window from a test.

Marionette is Firefox's built-in remote-control server (started with --marionette,
listening on 127.0.0.1:2828). Messages are length-prefixed JSON.
"""
import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time


class Marionette:
    def __init__(self, port=2828, timeout=60):
        deadline = time.time() + timeout
        while True:
            try:
                self.sock = socket.create_connection(("127.0.0.1", port), timeout=120)
                break
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(0.5)
        self.buf = b""
        self.id = 0
        self._recv()  # server hello
        self.send("WebDriver:NewSession", {})

    def _recv(self):
        while b":" not in self.buf:
            self.buf += self._read()
        length, _, rest = self.buf.partition(b":")
        length = int(length)
        while len(rest) < length:
            rest += self._read()
        self.buf = rest[length:]
        return json.loads(rest[:length])

    def _read(self):
        data = self.sock.recv(65536)
        if not data:
            raise ConnectionError("browser closed the Marionette connection")
        return data

    def send(self, name, params=None):
        self.id += 1
        msg = json.dumps([0, self.id, name, params or {}]).encode()
        self.sock.sendall(str(len(msg)).encode() + b":" + msg)
        _, _, error, result = self._recv()
        if error:
            raise RuntimeError(f"{name}: {error.get('error')}: {error.get('message')}")
        if isinstance(result, dict) and set(result) == {"value"}:
            return result["value"]
        return result

    def chrome(self):
        self.send("Marionette:SetContext", {"value": "chrome"})

    def content(self):
        self.send("Marionette:SetContext", {"value": "content"})

    def js(self, script, *args):
        """Run a function body; `return` gives the result."""
        return self.send("WebDriver:ExecuteScript", {"script": script, "args": list(args)})

    def js_async(self, script, *args, timeout_ms=30000):
        """Run a function body whose last argument is a callback (resolve)."""
        self.send("WebDriver:SetTimeouts", {"script": timeout_ms})
        return self.send("WebDriver:ExecuteAsyncScript", {"script": script, "args": list(args)})

    def wait(self, script, *args, timeout=20, what=None):
        deadline = time.time() + timeout
        while True:
            value = self.js(script, *args)
            if value:
                return value
            if time.time() > deadline:
                raise AssertionError(f"timed out waiting for: {what or script}")
            time.sleep(0.2)

    def screenshot(self, path):
        data = self.send("WebDriver:TakeScreenshot", {"full": True})
        with open(path, "wb") as f:
            f.write(base64.b64decode(data))

    def navigate(self, url):
        self.send("WebDriver:Navigate", {"url": url})

    def quit(self):
        try:
            self.send("Marionette:Quit", {"flags": ["eForceQuit"]})
        except Exception:
            pass


# Where uBlock Origin fetches newer filter lists, a few seconds after it starts in a new profile
# (docs/privacy.md). In tests these names are this computer, where nothing answers, so a test never
# reaches them; the lists inside the add-on are what it blocks with.
UBLOCK_LIST_HOSTS = ["ublockorigin.github.io", "ublockorigin.pages.dev", "cdn.jsdelivr.net", "raw.githubusercontent.com",
                     "publicsuffix.org", "pgl.yoyo.org", "malware-filter.gitlab.io", "curbengh.github.io"]


def launch(binary, prefs=None, profile=None, args=(), width=1440, height=900, remote=False):
    """Start the browser with a throwaway profile and return (process, Marionette, profile dir).

    With remote=True it is started with --new-instance instead of --no-remote: it still never hands its
    command line to another running copy, but a second process started on the same profile hands its
    addresses to it, as when another app opens a link (littlearc.py)."""
    profile = profile or tempfile.mkdtemp(prefix="arcla-profile-")
    # A port of our own, so a browser left over from another run can never be driven by mistake.
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    lines = {
        "marionette.port": port,
        "browser.shell.checkDefaultBrowser": False,
        "browser.aboutwelcome.enabled": False,
        "datareporting.policy.dataSubmissionEnabled": False,
        "toolkit.telemetry.reportingpolicy.firstRun": False,
        "browser.startup.homepage_override.mstone": "ignore",
        "startup.homepage_welcome_url": "",
        "app.update.enabled": False,
        "browser.tabs.warnOnClose": False,
        "browser.warnOnQuit": False,
        # On Windows a fresh profile otherwise asks the OS to pin the browser to the taskbar.
        "browser.bypassAutoTriggerActions": True,
        # Never offer to import from an Arc that happens to be on the test machine (arc.py turns it on).
        "arcla.arc.offer": False,
        # Marionette turns off what a real new profile does: install the add-ons in the app's
        # distribution/extensions/, which is how Arcla ships uBlock Origin (adblock.py).
        "extensions.installDistroAddons": True,
    }
    lines.update(prefs or {})
    local = [n for n in str(lines.get("network.dns.localDomains", "")).split(",") if n]
    lines["network.dns.localDomains"] = ",".join(local + [h for h in UBLOCK_LIST_HOSTS if h not in local])
    with open(os.path.join(profile, "user.js"), "a") as f:
        for key, value in lines.items():
            f.write(f"user_pref({json.dumps(key)}, {json.dumps(value)});\n")
    cmd = [binary, "--marionette", "--new-instance" if remote else "--no-remote", "--profile", profile,
           "--width", str(width), "--height", str(height), *args]
    # Driving the browser's own window (not just pages) needs this opt-in.
    env = dict(os.environ, MOZ_REMOTE_ALLOW_SYSTEM_ACCESS="1")
    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        return proc, Marionette(port), profile
    except BaseException:
        proc.kill()
        raise


def powershell(script, *args, check=False):
    """Run a PowerShell script block with string arguments ($args[0], ...), spaces in them included."""
    # -Command joins everything after it into one command line, so each argument is quoted here.
    quoted = " ".join("'" + str(a).replace("'", "''") + "'" for a in args)
    return subprocess.run(["powershell", "-NoProfile", "-Command", "& {" + script + "} " + quoted], check=check)


_WINDOWS_CAPTURE = r"""
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
# Physical pixels, or a scaled display is captured only in part.
Add-Type -Name Dpi -Namespace Arcla -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
[void][Arcla.Dpi]::SetProcessDPIAware()
$b =[System.Windows.Forms.SystemInformation]::VirtualScreen
$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
[System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen($b.Left, $b.Top, 0, 0, $bmp.Size)
$bmp.Save($args[0], [System.Drawing.Imaging.ImageFormat]::Png)
"""


def capture_screen(path):
    """Save the whole desktop, OS panels and window frames included. Returns False if no tool for it."""
    if sys.platform == "win32":
        return powershell(_WINDOWS_CAPTURE, path).returncode == 0
    if sys.platform == "darwin":
        cmd = ["screencapture", "-x", path]
    elif shutil.which("import"):
        cmd = ["import", "-window", "root", path]
    else:
        return False
    return subprocess.run(cmd, check=False).returncode == 0


def close(proc, client, profile=None):
    client.quit()
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        proc.kill()
    if profile:
        shutil.rmtree(profile, ignore_errors=True)
