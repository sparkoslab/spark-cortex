"""The real page in a hidden browser. Needs `pip install playwright` and `playwright install chromium`; skipped without them."""
import unittest

from .helpers import Case, Models

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


@unittest.skipUnless(sync_playwright, "playwright is not installed")
class Page(Case):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(args=["--mute-audio"])

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def open(self, where="", size=(1280, 800), **kw):
        self.start(**kw)
        self.url, self.bad = "http://localhost:%d" % self.port, []
        ctx = self.browser.new_context(viewport={"width": size[0], "height": size[1]})
        self.addCleanup(ctx.close)
        p = ctx.new_page()
        p.set_default_timeout(10000)
        p.on("pageerror", lambda e: self.bad.append(str(e)))
        p.on("console", lambda m: self.bad.append(m.text) if m.type == "error" and "409" not in m.text and "404" not in m.text else None)
        p.on("request", lambda r: self.bad.append("OUTSIDE " + r.url) if r.url.startswith("http") and not r.url.startswith(self.url) else None)
        self.addCleanup(lambda: self.assertEqual(self.bad, []))
        p.goto(self.url + "/" + where)
        p.wait_for_selector("#where:not([hidden])")
        return p

    def test_notes_links_and_versions(self):
        p = self.open(demo=True)
        p.click("#body a.wiki:has-text('Plant shelf')")
        p.wait_for_selector("#head h2:has-text('Plant shelf')")
        p.click("#body .md a.wiki:has-text('Filament')")
        p.wait_for_selector("#head h2:has-text('Filament')")
        p.go_back()
        p.wait_for_selector("#head h2:has-text('Plant shelf')")
        p.click("#list b:text-is('Parts drawer')")
        p.click("text=See what changed")
        p.wait_for_selector(".diff .del:has-text('nozzles | 5')")
        p.wait_for_selector(".diff .add:has-text('nozzles | 3')")
        p.click("[data-restore]")
        p.wait_for_selector(".md td:text-is('5')")

    def test_switching_models(self):
        p = self.open("#talk/main", demo=True)
        p.wait_for_selector(".switch:has-text('Local model took over from Cloud model')")
        p.fill("#text", "Remember that the ladder is in the garage")
        p.keyboard.press("Enter")
        p.wait_for_selector(".m:last-of-type a.wiki")
        p.select_option("#model", "Tiny model")
        p.wait_for_selector("#take:has-text('It gets your rules, 3 matching notes and all 13 messages')")
        p.click("#take button")
        p.click(".part:has-text('word for word') summary")
        p.wait_for_selector(".part[open] pre:has-text('the ladder is in the garage')")
        p.click("#box button[aria-label=Close]")
        p.fill("#text", "Where is the ladder?")
        p.click("#write button")
        p.wait_for_selector(".switch:has-text('Tiny model took over from Local model')")
        p.wait_for_selector(".m[data-who=agent] >> nth=6")
        self.assertIn("garage", p.locator(".m").last.inner_text())
        self.assertEqual(p.locator("#take").count(), 0)

    def test_search_everything(self):
        p = self.open(demo=True)
        p.fill("#q", "pump")
        for head in ("Notes", "Said in conversations", "In the archive"):
            p.wait_for_selector("#list .h:text-is('%s')" % head)
        p.click("#list a:has-text('You, ')")
        p.wait_for_selector(".m.hit:has-text('How long does the pump need to run?')")
        p.fill("#q", "prnter")
        p.wait_for_selector("text=close to “printer”")
        p.fill("#q", "zzqq")
        p.wait_for_selector("text=Nothing matches")

    def test_write_edit_and_a_conflict(self):
        p = self.open()
        p.click("[data-new]")
        p.fill("#box [name=title]", "Risky <img src=x onerror=alert(1)>")
        p.fill("#box [name=text]", "**bold** <script>document.title='hacked'</script> [[nobody]] [x](javascript:alert(1))")
        p.click("#box .primary")
        p.wait_for_selector(".md b:text-is('bold')")
        self.assertEqual((p.title(), p.locator("#page img, #page script, #page a[href^=javascript]").count()), ("Spark Cortex", 0))
        p.click("[data-edit]")
        p.fill("#raw", p.input_value("#raw") + "\nmy line")
        key = self.cortex.vault.list()[0]["key"]
        self.cortex.vault.edit(key, "Model A", self.cortex.vault.card(key)["version"], text="its line")
        p.wait_for_timeout(2800)                             # the page has heard about the change by now
        self.assertIn("my line", p.input_value("#raw"))
        p.click("[data-write]")
        p.wait_for_selector("#toast.on:has-text('changed by somebody else')")
        self.assertIn("my line", p.input_value("#raw"))
        p.click("[data-leave]")
        p.wait_for_selector(".md:has-text('its line')")
        p.click("[data-retire]")
        p.fill("#box [name=why]", "done")
        p.click("#box .primary")
        p.wait_for_selector("text=The vault is empty")

    def test_setup_and_a_real_talk(self):
        p, m = self.open("#setup"), Models(self)
        p.fill("#url", "127.0.0.1:%d" % m.port)
        p.click("[data-look]")
        p.wait_for_selector(".pill.ok:has-text('2 models found')")
        p.click("[data-more-models]")
        p.fill("[data-f=name]", "Watson")
        p.select_option("[data-f=model]", m.url + " big")
        p.click("[data-save]")
        p.wait_for_selector("text=Saved")
        p.click("[data-tab=talk]")
        p.fill("#text", "Hi")
        p.keyboard.press("Enter")
        p.wait_for_selector(".m:has-text('Hello.')")
        self.assertEqual((m.asked[0]["model"], self.cortex.sessions.turns()[-1]["by"]), ("big", "Watson"))

    def test_markdown(self):
        p = self.open()
        html = lambda s: p.evaluate("s => markdown(s)", s)            # noqa: E731
        for text, want in (("1. a\n2. b\n   - c\n\n3. d", "<ol><li>a</li><li>b<ul><li>c</li></ul></li><li>d</li></ol>"), ("a_b_c *i* **b**", "<p>a_b_c <i>i</i> <b>b</b></p>"), ("| a | b |\n|---|:-:|\n| 1 | `x|y` |", "<table><tr><th>a</th>"), ("```\n<b>\n```", "<pre><code>&lt;b&gt;</code></pre>"), ("> q", "<blockquote>q</blockquote>"), ("---", "<hr>"), ("x < y & z", "x &lt; y &amp; z")):
            self.assertIn(want, html(text))
        for text in ("", "\n\n", "- ", "|", "```", "[[", "**", "\u0001" + "9\u0002", "- a\n      - b\n - c\n1. d", "#", "> \n>", "*" * 2000, "[" * 2000, "| a\n|-"):
            html(text)

    def test_a_phone(self):
        p = self.open(size=(390, 844), demo=True)
        for tab, first in (("note", "Printer"), ("talk", "Main session"), ("archive", "cloud-timer")):
            p.click("[data-tab=%s]" % tab)
            p.click("#list a:has-text('%s') >> nth=0" % first)
            p.wait_for_selector("#page:visible")
            self.assertFalse(p.locator("#list").is_visible())
            self.assertLessEqual(p.evaluate("document.documentElement.scrollWidth"), 390)
            p.click("#head [data-back]")
            p.wait_for_selector("#list:visible")
        p.click("#gear")
        p.wait_for_selector(".cards")
        self.assertLessEqual(p.evaluate("document.documentElement.scrollWidth"), 390)

    def galaxy(self, where="", size=(1280, 800), **kw):
        """The 3D map, wired to the test, and how bright the drawing is: (share of lit points, share of very bright ones)."""
        self.start(**kw)
        self.url, self.bad = "http://localhost:%d" % self.port, []
        ctx = self.browser.new_context(viewport={"width": size[0], "height": size[1]}, reduced_motion="reduce")
        self.addCleanup(ctx.close)
        p = ctx.new_page()
        p.set_default_timeout(10000)
        p.on("pageerror", lambda e: self.bad.append(str(e)))
        p.on("console", lambda m: self.bad.append(m.text) if m.type == "error" else None)
        p.on("request", lambda r: self.bad.append("OUTSIDE " + r.url) if r.url.startswith("http") and not r.url.startswith(self.url) else None)
        self.addCleanup(lambda: self.assertEqual(self.bad, []))
        p.goto(self.url + "/cortex3d.html" + where)
        p.wait_for_selector("body.ready")
        p.wait_for_selector("#lobes button")
        return p

    @staticmethod
    def light(p):
        p.wait_for_timeout(1500)
        return p.evaluate("""() => new Promise(done => requestAnimationFrame(() => { const v = document.getElementById("c"), t = document.createElement("canvas"); t.width = 320; t.height = 200;
            const g = t.getContext("2d"); g.drawImage(v, 0, 0, 320, 200); const q = g.getImageData(0, 0, 320, 200).data; let lit = 0, hot = 0;
            for (let i = 0; i < q.length; i += 4) { lit += q[i + 2] > 60; hot += q[i + 2] > 170; } done([lit / 64000, hot / 64000]); }))""")

    def test_cortex3d_webgl(self):
        p = self.galaxy(demo=True)
        p.click("#fire")
        self.assertIn("180 neurons", p.locator("#count").text_content())
        self.assertEqual(p.inner_text("#id b"), "Example galaxy")
        full = self.light(p)
        p.click("#own")                                      # from the example to the small workshop
        p.wait_for_selector("#id b:text-is('Spark Cortex')")
        p.wait_for_selector("body.ready")
        self.assertIn("23 neurons", p.locator("#count").text_content())
        small = self.light(p)
        self.assertGreater(full[0], .12, full)               # dense: a good part of the picture glows
        self.assertGreater(full[1], .004, full)              # vivid: with bright stars in it
        self.assertGreater(full[1], 1.5 * small[1], (full, small))

    def test_the_galaxy_on_a_phone(self):
        p = self.galaxy(size=(390, 844), demo="dense")
        self.assertTrue(p.locator("#own").is_hidden())
        for sel in ("#id", "#tools", "#fire"):
            b = p.locator(sel).bounding_box()
            self.assertGreaterEqual(b["x"], 0)
            self.assertLessEqual(b["x"] + b["width"], 390, sel)
        p.evaluate("vg.select('home-server')")
        p.wait_for_selector("#card.on h1:text-is('Home server')")
        p.wait_for_selector("#text:has-text('Restart it only in the morning')")
        p.click("#kin button:has-text('Server rack')")
        p.wait_for_selector("#card.on h1:text-is('Server rack')")

    def test_your_own_empty_vault_offers_the_example(self):
        p = self.galaxy()
        self.assertIn("1 neuron ·", p.locator("#count").text_content())
        p.click("#own:has-text('See a full example')")
        p.wait_for_selector("#count:has-text('180 neurons')")
        p.evaluate("vg.select('tool-wall')")
        p.wait_for_selector("#text:has-text('French cleats')")

    def test_pure_black_glass(self):
        p = self.open(demo="dense")
        self.assertEqual(p.evaluate("[getComputedStyle(document.body).backgroundColor, getComputedStyle(document.body).backgroundImage]"), ["rgb(0, 0, 0)", "none"])
        for tab in ("note", "talk", "archive"):
            p.click("[data-tab=%s]" % tab)
            p.wait_for_selector("#tabs [data-tab=%s][aria-selected=true]" % tab)
            p.wait_for_selector("#list .it >> nth=9")
            self.assertGreaterEqual(p.locator("#list .it").count(), 12)
            for sel in ("#page", "#list .it >> nth=1"):      # nothing between you and the black is more than a tenth filled
                fill = p.locator(sel).evaluate("e => (getComputedStyle(e).backgroundColor.match(/[\\d.]+/g) || [])[3] ?? 1")
                self.assertLessEqual(float(fill), .1, (tab, sel))
        p.click("a:has-text('3D view')")
        p.wait_for_selector("#count:has-text('180 neurons')")


if __name__ == "__main__":
    unittest.main()
