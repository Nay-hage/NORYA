import html
import subprocess
import tempfile
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = PROJECT_ROOT / "backend" / "app" / "templates" / "dashboard.html"
STATIC_ROOT = PROJECT_ROOT / "backend" / "app" / "static"
VIEWPORT_SCRIPT = (
    PROJECT_ROOT / "backend" / "app" / "static" / "dashboard-viewport.js"
)
CHROME_PATHS = (
    Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
    Path("/Applications/Chromium.app/Contents/MacOS/Chromium"),
)


class DashboardBrowserTests(unittest.TestCase):
    def test_dashboard_views_are_keyboard_accessible_and_localized(self):
        chrome = next((path for path in CHROME_PATHS if path.exists()), None)
        if chrome is None:
            self.skipTest("Chrome or Chromium is required for the dashboard browser regression")

        document = TEMPLATE_PATH.read_text(encoding="utf-8")
        for asset in (
            "dashboard.css",
            "dashboard-frame-viewer.css",
            "dashboard-i18n.js",
            "dashboard-viewport.js",
            "dashboard.js",
        ):
            asset_uri = (STATIC_ROOT / asset).as_uri()
            document = document.replace(
                f'/dashboard/static/{asset}',
                asset_uri,
            )
        assertion_script = """
    <output id="navigation-test-result">pending</output>
    <script>
      window.addEventListener("DOMContentLoaded", () => window.setTimeout(() => {
        const visible = (id) => !document.getElementById(id).hidden;
        document.querySelector('[data-dashboard-target="ask"]').click();
        const askPassed = visible("ask") && visible("qa-history")
          && !visible("live-monitor") && location.hash === "#ask";
        document.getElementById("settings-open").click();
        const settingsPassed = visible("privacy") && !visible("ask")
          && document.getElementById("settings-open").getAttribute("aria-pressed") === "true";
        const language = document.getElementById("dashboard-language");
        language.value = "ar";
        language.dispatchEvent(new Event("change", { bubbles: true }));
        const rtlPassed = document.documentElement.lang === "ar"
          && document.documentElement.dir === "rtl"
          && document.getElementById("settings-view-title").textContent.trim() === "الإعدادات";
        document.querySelector('[data-dashboard-target="dashboard"]').click();
        const dashboardPassed = visible("live-monitor") && visible("timeline")
          && visible("search") && !visible("privacy") && !visible("qa-history")
          && document.querySelector('[data-nav-link][aria-current="page"]')?.dataset.dashboardTarget === "dashboard";
        const passed = askPassed && settingsPassed && rtlPassed && dashboardPassed;
        const result = document.getElementById("navigation-test-result");
        result.dataset.passed = String(passed);
        result.textContent = JSON.stringify({ askPassed, settingsPassed, rtlPassed, dashboardPassed });
      }, 100));
    </script>
"""
        document = document.replace("</body>", f"{assertion_script}</body>")

        with tempfile.TemporaryDirectory(prefix="norya-dashboard-navigation-") as directory:
            directory_path = Path(directory)
            page = directory_path / "navigation-test.html"
            page.write_text(document, encoding="utf-8")
            completed = subprocess.run(
                [
                    str(chrome),
                    "--headless=new",
                    "--disable-gpu",
                    "--hide-scrollbars",
                    "--no-first-run",
                    "--no-default-browser-check",
                    "--allow-file-access-from-files",
                    "--virtual-time-budget=1000",
                    f"--user-data-dir={directory_path / 'profile'}",
                    "--dump-dom",
                    page.as_uri(),
                ],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn('id="navigation-test-result"', completed.stdout)
        self.assertIn('data-passed="true"', completed.stdout, completed.stdout)

    def test_live_monitor_viewport_is_stable_during_refresh_and_viewer_transitions(self):
        chrome = next((path for path in CHROME_PATHS if path.exists()), None)
        if chrome is None:
            self.skipTest("Chrome or Chromium is required for the dashboard browser regression")

        viewport_code = VIEWPORT_SCRIPT.read_text(encoding="utf-8")
        document = f"""<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <style>
      html {{ scroll-behavior: smooth; scroll-padding-top: 24px; }}
      html.dashboard-reconciling {{ scroll-behavior: auto !important; overflow-anchor: none; }}
      body {{ margin: 0; }}
      main {{ margin-left: 240px; width: 900px; }}
      section {{ box-sizing: border-box; min-height: 500px; padding: 24px; }}
      #timeline {{ min-height: 1800px; }}
      #live-monitor {{ min-height: 900px; }}
      #live-video-shell {{ height: 640px; }}
      #stored-frame-fallback {{ height: 1400px; }}
      [hidden] {{ display: none !important; }}
    </style>
    <script>{viewport_code}</script>
  </head>
  <body>
    <main>
      <header id="page-header" style="height: 260px">Dashboard header</header>
      <section id="overview">Overview</section>
      <section id="timeline">Timeline</section>
      <section id="search">Search</section>
      <section id="ask">Ask</section>
      <section id="qa-history">History</section>
      <section id="live-monitor">
        <div id="live-video-shell">Live video</div>
        <div id="stored-frame-fallback" hidden>Stored frame fallback</div>
      </section>
      <section id="privacy">
        <div id="provider-panel" style="min-height: 360px">Provider settings</div>
      </section>
    </main>
    <output id="browser-test-result">pending</output>
    <script>
      const live = document.getElementById("live-monitor");
      const timeline = document.getElementById("timeline");
      const overview = document.getElementById("overview");
      const video = document.getElementById("live-video-shell");
      const fallback = document.getElementById("stored-frame-fallback");
      const privacy = document.getElementById("privacy");
      const provider = document.getElementById("provider-panel");
      const main = document.querySelector("main");
      const orderedSections = [live, overview, timeline, document.getElementById("search"), document.getElementById("ask"), document.getElementById("qa-history"), privacy];
      main.style.display = "flex";
      main.style.flexDirection = "column";
      orderedSections.forEach((section, index) => section.style.order = String(index + 1));
      window.scrollTo({{ top: 0, behavior: "instant" }});
      NoryaViewport.preserve(() => {{ live.style.minHeight = "1200px"; }});
      const noAutomaticInitialScroll = window.scrollY === 0;
      main.style.display = "block";
      orderedSections.forEach((section) => section.style.removeProperty("order"));
      live.style.minHeight = "900px";
      fallback.hidden = false;
      video.hidden = true;
      live.scrollIntoView({{ behavior: "instant", block: "start" }});
      window.scrollBy({{ top: 1100, behavior: "instant" }});
      const legacyWasVisible = live.getBoundingClientRect().bottom > 24;
      fallback.hidden = true;
      video.hidden = false;
      const legacyRemainedVisible = live.getBoundingClientRect().bottom > 24;

      timeline.style.minHeight = "1800px";
      fallback.hidden = false;
      video.hidden = true;
      live.scrollIntoView({{ behavior: "instant", block: "start" }});
      window.scrollBy({{ top: 1100, behavior: "instant" }});
      NoryaViewport.preserve(() => {{
        fallback.hidden = true;
        video.hidden = false;
      }}, {{ keepVisible: live }});
      const baseline = live.getBoundingClientRect().top;
      const samples = [];
      for (let index = 0; index < 12; index += 1) {{
        NoryaViewport.preserve(() => {{
          timeline.style.minHeight = index % 2 === 0 ? "900px" : "2100px";
        }});
        NoryaViewport.preserve(() => {{
          fallback.hidden = false;
          video.hidden = true;
        }}, {{ keepVisible: live }});
        NoryaViewport.preserve(() => {{
          fallback.hidden = true;
          video.hidden = false;
        }}, {{ keepVisible: live }});
        samples.push(live.getBoundingClientRect().top);
      }}
      const maximumDrift = Math.max(...samples.map((sample) => Math.abs(sample - baseline)));
      privacy.scrollIntoView({{ behavior: "instant", block: "start" }});
      window.scrollBy({{ top: 120, behavior: "instant" }});
      const providerBaseline = privacy.getBoundingClientRect().top;
      const providerSamples = [];
      for (let index = 0; index < 12; index += 1) {{
        NoryaViewport.preserve(() => {{
          provider.style.minHeight = index % 2 === 0 ? "360px" : "720px";
          provider.textContent = `Provider update ${{index}}`;
        }});
        providerSamples.push(privacy.getBoundingClientRect().top);
      }}
      const providerMaximumDrift = Math.max(
        ...providerSamples.map((sample) => Math.abs(sample - providerBaseline)),
      );
      const payload = {{
        legacyWasVisible,
        legacyRemainedVisible,
        baseline,
        samples,
        maximumDrift,
        providerBaseline,
        providerSamples,
        providerMaximumDrift,
        noAutomaticInitialScroll,
        passed: legacyWasVisible
          && !legacyRemainedVisible
          && noAutomaticInitialScroll
          && maximumDrift <= 2
          && providerMaximumDrift <= 2,
      }};
      const result = document.getElementById("browser-test-result");
      result.dataset.passed = String(payload.passed);
      result.textContent = JSON.stringify(payload);
    </script>
  </body>
</html>
"""

        with tempfile.TemporaryDirectory(prefix="norya-dashboard-browser-") as directory:
            directory_path = Path(directory)
            page = directory_path / "viewport-test.html"
            page.write_text(document, encoding="utf-8")
            completed = subprocess.run(
                [
                    str(chrome),
                    "--headless=new",
                    "--disable-gpu",
                    "--hide-scrollbars",
                    "--no-first-run",
                    "--no-default-browser-check",
                    f"--user-data-dir={directory_path / 'profile'}",
                    "--dump-dom",
                    page.as_uri(),
                ],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )

        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn('id="browser-test-result"', completed.stdout)
        self.assertIn('data-passed="true"', completed.stdout, completed.stdout)
        self.assertIn(
            '&quot;maximumDrift&quot;:0',
            html.escape(completed.stdout),
            completed.stdout,
        )
        self.assertIn(
            '&quot;legacyRemainedVisible&quot;:false',
            html.escape(completed.stdout),
            completed.stdout,
        )
        self.assertIn(
            '&quot;providerMaximumDrift&quot;:0',
            html.escape(completed.stdout),
            completed.stdout,
        )
        self.assertIn(
            '&quot;noAutomaticInitialScroll&quot;:true',
            html.escape(completed.stdout),
            completed.stdout,
        )


if __name__ == "__main__":
    unittest.main()
