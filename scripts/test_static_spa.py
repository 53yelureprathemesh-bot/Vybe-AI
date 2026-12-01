import threading
import http.server
import socketserver
import os
import sys
import json
from playwright.sync_api import sync_playwright

DIST_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend", "dist"))

class VercelSimHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIST_DIR, **kwargs)

    def do_GET(self):
        # Simulate frontend/vercel.json rewrite: anything not found in static assets returns index.html
        path = self.translate_path(self.path.split('?')[0])
        if not os.path.exists(path) or os.path.isdir(path) and not os.path.exists(os.path.join(path, 'index.html')):
            self.path = '/index.html'
        return super().do_GET()

    def do_POST(self):
        # Simulate Vercel static server returning 405 Method Not Allowed on POST
        self.send_response(405)
        self.end_headers()

    def log_message(self, format, *args):
        pass

def main():
    print("Starting Vercel Static SPA Simulator on port 4175 (no backend, 405 on POST, HTML rewrite on GET)...")
    httpd = socketserver.TCPServer(("127.0.0.1", 4175), VercelSimHandler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()

    console_errors = []
    network_405s = []
    results = []

    def rec(name, ok, detail=""):
        results.append((name, ok, detail))
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} {f'- {detail}' if detail else ''}", flush=True)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path=r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                headless=True
            )
            context = browser.new_context(viewport={"width": 1280, "height": 800})
            page1 = context.new_page()
            page1.on("console", lambda m: console_errors.append(f"{m.type}: {m.text}") if m.type == "error" else None)
            page1.on("pageerror", lambda e: console_errors.append(f"Uncaught: {e}"))
            page1.on("response", lambda r: network_405s.append(f"{r.status} {r.url}") if r.status >= 400 else None)

            # Fresh visit (NO pre-seeded localStorage!)
            page1.goto("http://127.0.0.1:4175/")
            page1.wait_for_timeout(2000)

            # 1. Home Dashboard
            home_text = page1.evaluate("() => document.body.innerText")
            rec("Home Dashboard renders on Vercel simulator", "Active Focus Session" in home_text or "Next Best Break" in home_text)

            # 2. Journey Analytics (fresh visit - must auto-populate past completed tasks!)
            page1.evaluate("window.__vybeNavigate('journey')")
            page1.wait_for_timeout(1500)
            journey_text = page1.evaluate("() => document.body.innerText")
            has_tasks = "EyeCare" in journey_text and "DeskYoga" in journey_text and "0 tasks" not in journey_text
            rec("Journey Analytics auto-populates past completed tasks on fresh visit", has_tasks)

            # 3. Check-in (must show Primary + Multiple Alternative Options)
            page1.evaluate("window.__vybeNavigate('checkin')")
            page1.wait_for_timeout(1500)
            page1.locator("form button:has-text('Stressed'), button:has-text('Stressed')").nth(1).click()
            page1.locator("button[type='submit']").first.click()
            page1.wait_for_timeout(1500)
            checkin_html = page1.evaluate("() => document.body.textContent")
            rec("Check-in displays Primary Recommendation", "Primary Recommendation" in checkin_html)
            rec("Check-in displays Multiple Alternative Options", "Alternative Options" in checkin_html and "More Options" in checkin_html)

            # 4. AI Wellness Assistant + User Login Awareness + Age + Casual + Guardrail
            page1.evaluate("window.__vybeNavigate('assistant')")
            page1.wait_for_timeout(1000)
            chat_input = page1.locator("input[placeholder*='Message VYBE'], input[type='text']").first
            chat_input.fill("hello how are you")
            page1.keyboard.press("Enter")
            page1.wait_for_timeout(1000)
            chat_text = page1.evaluate("() => document.body.innerText")
            rec("AI Assistant handles casual 'hello how are you'", "doing great" in chat_text.lower() or "wellness companion" in chat_text.lower())

            chat_input.fill("write python code for sorting")
            page1.keyboard.press("Enter")
            page1.wait_for_timeout(1000)
            chat_text = page1.evaluate("() => document.body.innerText")
            rec("AI Assistant enforces wellness guardrail on coding request", "health" in chat_text.lower() or "wellness" in chat_text.lower())

            # 5. Smart Break Planner (dynamic config update!)
            page1.evaluate("window.__vybeNavigate('planner')")
            page1.wait_for_timeout(1000)
            plan_text = page1.evaluate("() => document.body.innerText")
            rec("Planner builds full workday timeline offline", "Deep Work Session" in plan_text and "Lunch & Quiet Hours" in plan_text)

            # 6. Relaxation Zone
            page1.evaluate("window.__vybeNavigate('relaxation')")
            page1.wait_for_timeout(1000)
            relax_text = page1.evaluate("() => document.body.innerText")
            rec("Relaxation Zone loads activities", "EyeCare" in relax_text and "DeskYoga" in relax_text)

            # 7. Settings & Multi-Tab Sync
            page1.evaluate("window.__vybeNavigate('settings')")
            page1.wait_for_timeout(1000)
            settings_text = page1.evaluate("() => document.body.innerText")
            rec("Settings loads properly", "Work Schedule" in settings_text or "Preferences" in settings_text)

            # 8. Multi-tab simultaneous dashboards
            page2 = context.new_page()
            page2.on("console", lambda m: console_errors.append(f"Tab2 {m.type}: {m.text}") if m.type == "error" else None)
            page2.on("response", lambda r: network_405s.append(f"Tab2 {r.status} {r.url}") if r.status >= 400 else None)
            page2.goto("http://127.0.0.1:4175/")
            page2.wait_for_timeout(1200)
            page2.evaluate("window.__vybeNavigate('journey')")
            page2.wait_for_timeout(1000)
            tab2_text = page2.evaluate("() => document.body.innerText")
            rec("Tab 2 simultaneous Journey Analytics displays past tasks", "My Wellness Journey" in tab2_text and "EyeCare" in tab2_text)

            rec("Zero console errors & zero 405/404 network failures on Vercel simulator", len(console_errors) == 0 and len(network_405s) == 0, f"errors={console_errors}, http_err={network_405s}")

            browser.close()
    finally:
        httpd.shutdown()

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\nVercel SPA Simulator Audit: {passed}/{len(results)} passed", flush=True)
    sys.exit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
