"""Lägger in menykommandot Grok Link i en Vectorworks-version (t.ex. 2027).

Används av `vwlink install`. Tre saker behövs:
1. vectorworks\\Grok Link.vsm kopieras till <användarmapp>\\<år>\\Plug-ins.
2. Grok Link läggs in i Tools-menyn i arbetsytan (standard: Spotlight).
   Finns ingen egen kopia av arbetsytan tas Vectorworks original som grund.
   En befintlig kopia säkerhetskopieras först.
3. Vectorworks inställningar pekas om till den kopian, om de pekar på
   originalet med samma namn (vanligt efter Migration Manager).

Allt som redan är på plats lämnas orört. Vectorworks måste vara stängt när
något ska ändras, och nästa start laddar kommandot.
"""

import filecmp
import os
import re
import shutil
import subprocess
import time
from xml.sax.saxutils import escape, unescape

HERE = os.path.dirname(os.path.abspath(__file__))
VSM_NAME = "Grok Link.vsm"
VSM_SRC = os.path.join(HERE, "vectorworks", VSM_NAME)
LISTENER = os.path.join(HERE, "vectorworks", "vwlink_listen.py")
ITEM = "net.vectorworks.workspaceitem.menuitem.Grok_x20Link"
TOOLS_MENU = "net.vectorworks.workspaceitem.menu.6C98F4E0-9E8E-11DB-B5DD-000F1F82BA93"
AFTER = "<net.vectorworks.workspaceitem.menuitem.MigrationManager/>"


class InstallError(Exception):
    pass


def program_dir(year):
    return os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Vectorworks %d" % year)


def user_dir(year):
    return os.path.join(os.environ.get("APPDATA", ""), "Nemetschek", "Vectorworks", str(year))


def installed_years():
    base = os.environ.get("ProgramFiles", r"C:\Program Files")
    try:
        names = os.listdir(base)
    except OSError:
        return []
    return sorted(int(m.group(1)) for m in (re.fullmatch(r"Vectorworks (\d{4})", n) for n in names) if m)


def running(year):
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Vectorworks%d.exe" % year, "/NH"],
                         capture_output=True, text=True).stdout
    return ("vectorworks%d.exe" % year) in out.lower()


def add_menu_item(text):
    """Arbetsytans XML med Grok Link i Tools-menyn, eller None om den redan finns.
    Radslut och indrag följer filen. Löpnumret (ResourceManagerID) blir
    det högsta i filen + 1; Vectorworks numrerar om när den sparar."""
    if "<%s/>" % ITEM in text:
        return None
    nl = "\r\n" if "\r\n" in text else "\n"
    start = text.find("<%s>" % TOOLS_MENU)
    if start < 0:
        raise InstallError("Hittar inte Tools-menyn i arbetsytan.")
    end = text.find("</%s>" % TOOLS_MENU, start)
    i = text.find(AFTER, start, end)
    if i >= 0:
        indent = text[text.rfind(nl, 0, i) + len(nl):i]
        pos = i + len(AFTER)
        text = text[:pos] + nl + indent + "<%s/>" % ITEM + text[pos:]
    else:  # sist i menyn
        j = text.rfind("</MenuItems>", start, end)
        line = text.rfind(nl, 0, j) + len(nl)
        text = text[:line] + text[line:j] + "  <%s/>" % ITEM + nl + text[line:]

    if "<%s>" % ITEM not in text:
        ids = [int(x) for x in re.findall(r"<ResourceManagerID>(\d+)</ResourceManagerID>", text)]
        closing = nl + "  </MenuItems>"  # definitionerna ligger i den yttersta MenuItems
        k = text.rfind(closing)
        if k < 0:
            raise InstallError("Hittar inte menydefinitionerna i arbetsytan.")
        block = nl.join([
            "",
            "    <%s>" % ITEM,
            "      <ResourceManagerID>%d</ResourceManagerID>" % (max(ids, default=0) + 1),
            "      <UniversalName>Grok_x20Link</UniversalName>",
            "    </%s>" % ITEM,
        ])
        text = text[:k] + block + text[k:]
    return text


def _read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def _vsm_points_here(path):
    """Pekar menykommandot på den här mappens lyssnare? None om det inte syns."""
    with open(path, "rb") as f:
        m = re.search(rb"open\(r'([^']+vwlink_listen\.py)'", f.read())
    if not m:
        return None
    return os.path.normcase(m.group(1).decode("utf-8", "replace")) == os.path.normcase(LISTENER)


def install(year=None, workspace="Spotlight"):
    years = installed_years()
    if year is None:
        if not years:
            raise InstallError("Hittar ingen Vectorworks i %s." % os.environ.get("ProgramFiles"))
        year = years[-1]
    udir = user_dir(year)
    if not os.path.isdir(udir):
        raise InstallError("Användarmappen %s finns inte. Starta Vectorworks %d en gång först." % (udir, year))
    if not os.path.isfile(VSM_SRC):
        raise InstallError("%s saknas." % VSM_SRC)

    vsm_dst = os.path.join(udir, "Plug-ins", VSM_NAME)
    need_vsm = not (os.path.isfile(vsm_dst) and filecmp.cmp(VSM_SRC, vsm_dst, shallow=False))

    ws_user = os.path.join(udir, "Workspaces", workspace + ".vww")
    ws_from = ws_user if os.path.isfile(ws_user) else os.path.join(program_dir(year), "Workspaces", workspace + ".vww")
    if not os.path.isfile(ws_from):
        raise InstallError("Arbetsytan %s finns inte för Vectorworks %d." % (workspace, year))
    old = _read(ws_from)
    new = add_menu_item(old)
    need_ws = new is not None or ws_from != ws_user

    result = {"vectorworks": year, "workspace": ws_user, "plugin": vsm_dst, "changed": [], "warnings": []}
    points = _vsm_points_here(VSM_SRC)
    if points is False:
        result["warnings"].append(
            "Grok Link.vsm pekar inte på %s. Ändra raden i Plug-in Manager "
            "(Tools > Plug-ins > Plug-in Manager > Grok Link > Edit Script) "
            "och kopiera sedan filen till vectorworks-mappen." % LISTENER)

    # Vectorworks startar med den arbetsyta som står i inställningarna. Efter en
    # migrering är det ofta originalet i Program Files, inte kopian med Grok Link.
    prefs = os.path.join(udir, "Settings", "Vectorworks Preferences.xml")
    prefs_text = _read(prefs) if os.path.isfile(prefs) else ""
    m = re.search(r"<defaultWorkspace>(.*?)</defaultWorkspace>", prefs_text)
    prefs_new = None
    if m and os.path.normcase(unescape(m.group(1))) != os.path.normcase(ws_user):
        current = unescape(m.group(1))
        if os.path.basename(current).lower() == (workspace + ".vww").lower():
            prefs_new = prefs_text[:m.start(1)] + escape(ws_user) + prefs_text[m.end(1):]
        else:
            result["warnings"].append(
                "Vectorworks %d använder arbetsytan %s, men Grok Link lades i %s. Kör install "
                "--workspace %s, eller välj Tools > Workspaces > %s i Vectorworks."
                % (year, current, workspace, os.path.splitext(os.path.basename(current))[0], workspace))
    need_prefs = prefs_new is not None

    if not (need_vsm or need_ws or need_prefs):
        result["status"] = "redan installerat"
        return result
    if running(year):
        raise InstallError("Stäng Vectorworks %d först. Nästa start laddar Grok Link." % year)

    if need_vsm:
        os.makedirs(os.path.dirname(vsm_dst), exist_ok=True)
        shutil.copy2(VSM_SRC, vsm_dst)
        result["changed"].append("plugin")
    if need_ws:
        os.makedirs(os.path.dirname(ws_user), exist_ok=True)
        if os.path.isfile(ws_user):
            backup = ws_user + ".fore-vwlink-%s" % time.strftime("%Y%m%d-%H%M%S")
            shutil.copy2(ws_user, backup)
            result["backup"] = backup
        with open(ws_user, "w", encoding="utf-8", newline="") as f:
            f.write(new if new is not None else old)
        result["changed"].append("workspace")
    if need_prefs:
        shutil.copy2(prefs, prefs + ".fore-vwlink-%s" % time.strftime("%Y%m%d-%H%M%S"))
        with open(prefs, "w", encoding="utf-8", newline="") as f:
            f.write(prefs_new)
        result["changed"].append("preferences")
    result["status"] = "installerat: starta Vectorworks %d och välj Tools > Grok Link" % year
    return result


SKILL_SRC = os.path.join(HERE, "claude-code", "SKILL.md")


def skill_dir():
    return os.path.join(os.path.expanduser("~"), ".claude", "skills", "vwlink")


def render_skill():
    with open(SKILL_SRC, encoding="utf-8") as f:
        return f.read().replace("{VWLINK}", HERE)


def install_skill():
    """Kopierar Claude Code-skillen till ~/.claude/skills/vwlink med den här mappens sökväg ifylld."""
    dst = os.path.join(skill_dir(), "SKILL.md")
    text = render_skill()
    try:
        with open(dst, encoding="utf-8") as f:
            if f.read() == text:
                return {"skill": dst, "status": "redan installerad"}
    except OSError:
        pass
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return {"skill": dst, "status": "installerad: gäller från nästa Claude Code-session"}
