"""Tester för vwlink som inte behöver Vectorworks.

Kör: py -3 -m unittest test_vwlink -v   (i vwlink-mappen)

En låtsas-`vs` driver lyssnaren, och CLI:t körs som en riktig process mot
en tillfällig hemmapp. Installationen testas mot en påhittad "Vectorworks 2099"
i en tillfällig mapp. Inget i den riktiga användarmappen rörs.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CLI = os.path.join(HERE, "vwlink.py")
LISTENER = os.path.join(HERE, "vectorworks", "vwlink_listen.py")
sys.path.insert(0, HERE)
import vwlink_install  # noqa: E402

FAKE_VS = textwrap.dedent('''
    import json, subprocess, sys, time
    CALLS = json.loads(open(sys.argv[1], encoding="utf-8").read())
    OUT = []
    TEXTS = []
    def GetPluginInfo(): return (True, "Claude Link", 0)
    def CreateLayout(title, *a):
        TEXTS.append(title)
        return 1
    def CreateStaticText(d, i, text, *a): TEXTS.append(text)
    def SetFirstLayoutItem(*a): pass
    def SetBelowItem(*a): pass
    def RegisterDialogForTimerEvents(*a): pass
    def DeregisterDialogFromTimerEvents(*a): pass
    def SetItemText(*a): pass
    def GetFName(): return "Test.vwx"
    def GetVersion(): return (31, 7, 0, 2)
    def ReDrawAll(): pass
    def RunLayoutDialog(d, handler):
        handler(12255, 0)
        for argv in CALLS:
            p = subprocess.Popen([sys.executable, sys.argv[2]] + argv, stdout=subprocess.PIPE, text=True)
            while p.poll() is None:
                handler(0, 0)
                time.sleep(0.02)
            OUT.append({"code": p.returncode, "out": json.loads(p.stdout.read())})
        OUT.append(TEXTS)
        open(sys.argv[3], "w", encoding="utf-8").write(json.dumps(OUT))
''')

DRIVER = textwrap.dedent('''
    import sys
    sys.path.insert(0, sys.argv[4])
    exec(compile(open(sys.argv[5], encoding="utf-8").read(), "<string>", "exec"), {"__name__": "__main__"})
''')


class ListenerAndCli(unittest.TestCase):
    def run_session(self, calls):
        """Kör lyssnaren med låtsas-vs; CLI-anropen i `calls` görs medan den lyssnar."""
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "fakevs"))
            with open(os.path.join(tmp, "fakevs", "vs.py"), "w", encoding="utf-8") as f:
                f.write(FAKE_VS)
            with open(os.path.join(tmp, "calls.json"), "w", encoding="utf-8") as f:
                json.dump(calls, f)
            env = dict(os.environ, USERPROFILE=tmp, HOME=tmp)
            subprocess.run([sys.executable, "-c", DRIVER, os.path.join(tmp, "calls.json"), CLI,
                            os.path.join(tmp, "out.json"), os.path.join(tmp, "fakevs"), LISTENER],
                           env=env, check=True, timeout=60)
            self.assertFalse(os.path.exists(os.path.join(tmp, ".vwlink", "listener.json")),
                             "hjärtslaget ska tas bort när lyssnaren stängs")
            with open(os.path.join(tmp, "out.json"), encoding="utf-8") as f:
                return json.load(f)

    def test_ping_run_and_error(self):
        ping, run, err, texts = self.run_session([["ping"], ["run", "-c", "print('hej'); 6 * 7"], ["run", "-c", "1/0"]])
        self.assertEqual(ping["code"], 0)
        self.assertEqual(ping["out"]["value"]["document"], "Test.vwx")
        self.assertEqual(run["out"]["value"], 42)
        self.assertEqual(run["out"]["stdout"], "hej\n")
        self.assertEqual(err["code"], 1)
        self.assertIn("ZeroDivisionError", err["out"]["error"])
        self.assertTrue(err["out"]["traceback"].splitlines()[1].strip().startswith('File "<vwlink>"'),
                        "tracebacken ska börja i jobbets kod, inte i lyssnaren")
        self.assertEqual(texts[0], "Claude Link", "fönstret ska heta som menykommandot")
        self.assertTrue(texts[1].startswith("Claude kan styra"))

    def test_not_listening_and_old_listener(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, USERPROFILE=tmp, HOME=tmp)
            p = subprocess.run([sys.executable, CLI, "ping"], env=env, capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)
            self.assertIn("lyssnar inte", json.loads(p.stdout)["error"])
            os.makedirs(os.path.join(tmp, ".vwlink"))
            with open(os.path.join(tmp, ".vwlink", "listener.json"), "w") as f:
                json.dump({"protocol": 0, "time": 9e12}, f)
            p = subprocess.run([sys.executable, CLI, "ping"], env=env, capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)
            self.assertIn("annan version", json.loads(p.stdout)["error"])

    def test_protocol_matches(self):
        def protocol(path):
            with open(path, encoding="utf-8") as f:
                return re.search(r"^PROTOCOL = (\d+)", f.read(), re.M).group(1)
        self.assertEqual(protocol(CLI), protocol(LISTENER),
                         "höj PROTOCOL i både vwlink.py och vwlink_listen.py")

    def test_listener_is_ascii(self):
        with open(LISTENER, encoding="utf-8") as f:
            self.assertTrue(all(ord(c) < 128 for c in f.read()), "lyssnaren ska vara ren ASCII")


WORKSPACE = """<?xml version="1.0" encoding="UTF-8" standalone="no" ?>\r
<W>\r
  <Menus>\r
    <net.vectorworks.workspaceitem.menu.6C98F4E0-9E8E-11DB-B5DD-000F1F82BA93>\r
      <DisplayName>Tools</DisplayName>\r
      <MenuItems>\r
        <net.vectorworks.workspaceitem.menuitem.Plug_x2dins/>\r
%s      </MenuItems>\r
    </net.vectorworks.workspaceitem.menu.6C98F4E0-9E8E-11DB-B5DD-000F1F82BA93>\r
  </Menus>\r
  <MenuItems>\r
    <net.vectorworks.workspaceitem.menuitem.X>\r
      <ResourceManagerID>41</ResourceManagerID>\r
    </net.vectorworks.workspaceitem.menuitem.X>\r
  </MenuItems>\r
</W>\r
"""
MIGRATION = "        <net.vectorworks.workspaceitem.menuitem.MigrationManager/>\r\n"
ITEM_LINE = "        <net.vectorworks.workspaceitem.menuitem.Grok_x20Link/>\r\n"
CLAUDE_LINE = "        <net.vectorworks.workspaceitem.menuitem.Claude_x20Link/>\r\n"


class MenuItem(unittest.TestCase):
    def test_after_migration_manager(self):
        new = vwlink_install.add_menu_items(WORKSPACE % MIGRATION)
        self.assertIn(MIGRATION + ITEM_LINE + CLAUDE_LINE, new)
        self.assertIn("<ResourceManagerID>42</ResourceManagerID>", new)
        self.assertIn("<UniversalName>Claude_x20Link</UniversalName>", new)
        self.assertIsNone(vwlink_install.add_menu_items(new), "andra gången ska inget ändras")
        self.assertEqual(new.count("\n"), new.count("\r\n"), "radsluten ska vara kvar")

    def test_last_in_menu_without_migration_manager(self):
        new = vwlink_install.add_menu_items(WORKSPACE % "")
        self.assertIn("Plug_x2dins/>\r\n" + ITEM_LINE + CLAUDE_LINE + "      </MenuItems>", new)

    def test_mixed_line_endings(self):
        # som efter Migration Manager: nästan bara LF, några enstaka CRLF
        text = (WORKSPACE % MIGRATION).replace("\r\n", "\n").replace("<W>\n", "<W>\r\n", 1)
        new = vwlink_install.add_menu_items(text)
        self.assertIn(MIGRATION.replace("\r\n", "\n") + ITEM_LINE.replace("\r\n", "\n"), new)
        self.assertEqual(new.count("\r\n"), 1, "inga nya CRLF")

    def test_claude_added_after_existing_grok(self):
        with_grok = vwlink_install.add_menu_items(WORKSPACE % MIGRATION, ["Grok Link"])
        new = vwlink_install.add_menu_items(with_grok)
        self.assertIn(MIGRATION + ITEM_LINE + CLAUDE_LINE, new)
        self.assertEqual(new.count("<UniversalName>Grok_x20Link</UniversalName>"), 1)

    def test_real_workspace(self):
        path = os.path.join(vwlink_install.program_dir(2026), "Workspaces", "Spotlight.vww")
        if not os.path.isfile(path):
            self.skipTest("Vectorworks 2026 saknas")
        with open(path, encoding="utf-8", newline="") as f:
            new = vwlink_install.add_menu_items(f.read())
        tools = new[new.find("<%s>" % vwlink_install.TOOLS_MENU):new.find("</%s>" % vwlink_install.TOOLS_MENU)]
        self.assertIn(vwlink_install.AFTER + "\r\n" + ITEM_LINE + CLAUDE_LINE.rstrip("\r\n"), tools)
        for name in vwlink_install.COMMANDS:
            self.assertEqual(new.count("<%s>" % vwlink_install.item(name)), 1)


class PluginFiles(unittest.TestCase):
    def test_claude_is_grok_renamed(self):
        with open(vwlink_install.vsm_src("Grok Link"), "rb") as f:
            grok = f.read()
        with open(vwlink_install.vsm_src("Claude Link"), "rb") as f:
            claude = f.read()
        self.assertEqual(len(grok), len(claude))
        for start in (0x06, 0xa2):  # Pascal-strängar i fält på 64 byte
            self.assertEqual(grok[start:start + 10], b"\x09Grok Link")
            self.assertEqual(claude[start:start + 12], b"\x0bClaude Link")
            grok = grok[:start] + bytes(64) + grok[start + 64:]
            claude = claude[:start] + bytes(64) + claude[start + 64:]
        self.assertEqual(grok, claude, "allt utom namnen ska vara lika")


class Install(unittest.TestCase):
    PREFS = '<?xml version="1.0" encoding="UTF-8"?>\n<P>\n    <defaultWorkspace>%s</defaultWorkspace>\n</P>\n'

    def fake_vectorworks(self, tmp, default_workspace):
        """Påhittad Vectorworks 2099: original-arbetsyta och inställningar som pekar på den."""
        pf, appdata = os.path.join(tmp, "pf"), os.path.join(tmp, "appdata")
        original = os.path.join(pf, "Vectorworks 2099", "Workspaces", "Spotlight.vww")
        udir = os.path.join(appdata, "Nemetschek", "Vectorworks", "2099")
        os.makedirs(os.path.dirname(original))
        os.makedirs(os.path.join(udir, "Settings"))
        with open(original, "w", encoding="utf-8", newline="") as f:
            f.write(WORKSPACE % MIGRATION)
        prefs = os.path.join(udir, "Settings", "Vectorworks Preferences.xml")
        with open(prefs, "w", encoding="utf-8", newline="") as f:
            f.write(self.PREFS % default_workspace.replace("{original}", original))
        return pf, appdata, prefs

    def run_install(self, pf, appdata, *calls):
        old = {k: os.environ.get(k) for k in ("ProgramFiles", "APPDATA")}
        os.environ.update(ProgramFiles=pf, APPDATA=appdata)
        try:
            return [vwlink_install.install(*c) for c in calls]
        finally:
            for k, v in old.items():
                os.environ[k] = v

    def test_fresh_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            pf, appdata, prefs = self.fake_vectorworks(tmp, "{original}")
            first, second = self.run_install(pf, appdata, (), (2099,))  # utan år: nyaste = 2099
            self.assertEqual(first["vectorworks"], 2099)
            self.assertEqual(sorted(first["changed"]),
                             ["Claude Link.vsm", "Grok Link.vsm", "preferences", "workspace"])
            self.assertEqual(first["warnings"], [])
            self.assertEqual(second["status"], "redan installerat")
            with open(first["workspace"], encoding="utf-8", newline="") as f:
                self.assertIn(ITEM_LINE + CLAUDE_LINE, f.read())
            self.assertTrue(all(os.path.isfile(p) for p in first["plugins"]))
            with open(prefs, encoding="utf-8") as f:
                self.assertIn("<defaultWorkspace>%s</defaultWorkspace>" % first["workspace"], f.read())

    def test_other_workspace_only_warns(self):
        with tempfile.TemporaryDirectory() as tmp:
            pf, appdata, prefs = self.fake_vectorworks(tmp, r"C:\x\Architect.vww")
            (res,) = self.run_install(pf, appdata, (2099,))
            self.assertNotIn("preferences", res["changed"])
            self.assertIn("Architect", res["warnings"][0])
            with open(prefs, encoding="utf-8") as f:
                self.assertIn(r"C:\x\Architect.vww", f.read())


class Skill(unittest.TestCase):
    def test_template(self):
        text = vwlink_install.render_skill()
        self.assertTrue(text.startswith("---\nname: vwlink\n"))
        self.assertNotIn("{VWLINK}", text)
        self.assertIn(os.path.join(HERE, "vwlink.py"), text)

    def test_install_into_temp_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = {k: os.environ.get(k) for k in ("USERPROFILE", "HOME")}
            os.environ.update(USERPROFILE=tmp, HOME=tmp)
            try:
                first = vwlink_install.install_skill()
                second = vwlink_install.install_skill()
            finally:
                for k, v in old.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
            self.assertTrue(first["skill"].startswith(tmp))
            self.assertEqual(second["status"], "redan installerad")


if __name__ == "__main__":
    unittest.main()
