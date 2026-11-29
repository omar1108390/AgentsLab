"""Screenshot a dashboard page with headless Edge/Chrome over the DevTools protocol.

    python scripts/screenshot.py http://localhost:5173/sources/8 out/report.png --wait-text "Readiness score"

Waits until the text appears (or a timeout), prints console errors, saves a full-page PNG.
"""
import argparse, base64, json, os, shutil, subprocess, sys, tempfile, time, urllib.request
import websocket

BROWSERS = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe", "chromium", "google-chrome"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url"); ap.add_argument("out")
    ap.add_argument("--wait-text", default=None); ap.add_argument("--width", type=int, default=1300)
    ap.add_argument("--timeout", type=float, default=20); ap.add_argument("--click-text", default=None)
    a = ap.parse_args()
    exe = next((b for b in BROWSERS if os.path.exists(b) or shutil.which(b)), None)
    if not exe:
        sys.exit("no Chromium-based browser found")
    profile = tempfile.mkdtemp()
    port = 9333
    proc = subprocess.Popen([exe, "--headless=new", f"--remote-debugging-port={port}", f"--user-data-dir={profile}",
                             "--disable-gpu", "--hide-scrollbars", f"--window-size={a.width},900", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
                page = next(t for t in tabs if t["type"] == "page"); break
            except Exception:
                time.sleep(0.2)
        ws = websocket.create_connection(page["webSocketDebuggerUrl"], timeout=30)
        msg_id = [0]; errors = []

        def call(method, **params):
            msg_id[0] += 1
            ws.send(json.dumps({"id": msg_id[0], "method": method, "params": params}))
            while True:
                m = json.loads(ws.recv())
                if m.get("method") == "Runtime.consoleAPICalled" and m["params"]["type"] in ("error", "warning"):
                    errors.append(" ".join(str(x.get("value", x.get("description", ""))) for x in m["params"]["args"]))
                if m.get("method") == "Runtime.exceptionThrown":
                    errors.append(m["params"]["exceptionDetails"].get("exception", {}).get("description", "exception"))
                if m.get("id") == msg_id[0]:
                    return m.get("result", {})

        call("Runtime.enable"); call("Page.enable")
        call("Page.navigate", url=a.url)
        js_has = lambda t: f"document.body && document.body.innerText.includes({json.dumps(t)})"
        deadline = time.time() + a.timeout
        found = a.wait_text is None
        while time.time() < deadline and not found:
            found = call("Runtime.evaluate", expression=js_has(a.wait_text), returnByValue=True)["result"].get("value")
            if not found: time.sleep(0.3)
        if a.click_text:
            call("Runtime.evaluate", expression=f"[...document.querySelectorAll('button')].find(b => b.innerText.includes({json.dumps(a.click_text)}))?.click()")
        time.sleep(0.8)
        h = call("Runtime.evaluate", expression="document.documentElement.scrollHeight", returnByValue=True)["result"]["value"]
        call("Emulation.setDeviceMetricsOverride", width=a.width, height=int(h), deviceScaleFactor=1, mobile=False)
        shot = call("Page.captureScreenshot", format="png", captureBeyondViewport=True)
        open(a.out, "wb").write(base64.b64decode(shot["data"]))
        print(f"saved {a.out} ({a.width}x{h}) wait-text {'found' if found else 'NOT FOUND'}")
        for e in errors: print("console:", e[:300])
        return 0 if found else 1
    finally:
        proc.kill()
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
