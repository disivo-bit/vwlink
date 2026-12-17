"""Lägger in menykommandona Grok Link och Claude Link i en Vectorworks-version.

Används av `vwlink install`. Tre saker behövs:
1. vectorworks\\<namn>.vsm kopieras till <användarmapp>\\<år>\\Plug-ins.
2. Kommandona läggs in i Tools-menyn i arbetsytan (standard: Spotlight),
   efter Migration Manager. Finns ingen egen kopia av arbetsytan tas
   Vectorworks original som grund. En befintlig kopia säkerhetskopieras först.
3. Vectorworks inställningar pekas om till den kopian, om de pekar på
   originalet med samma namn (vanligt efter Migration Manager).

Båda kommandona kör samma lyssnare (vectorworks\\vwlink_listen.py), som
läser kommandots namn och visar det i fönstret. Claude Link.vsm är en kopia
av Grok Link.vsm där bara de två namnfälten (64 byte vardera) är ändrade.

Allt som redan är på plats lämnas orört. Vectorworks måste vara stängt när
något ska ändras, och nästa start laddar kommandona.
"""

import filecmp
import os
import re
import shutil
import subprocess
import time
from xml.sax.saxutils import escape, unescape

HERE = os.path.dirname(os.path.abspath(__file__))
COMMANDS = ["Grok Link", "Claude Link"]  # i menyordning
LISTENER = os.path.join(HERE, "vectorworks", "vwlink_listen.py")
TOOLS_MENU = "net.vectorworks.workspaceitem.menu.6C98F4E0-9E8E-11DB-B5DD-000F1F82BA93"
AFTER = "<net.vectorworks.workspaceitem.menuitem.MigrationManager/>"


def universal(name):
    """Vectorworks namn i arbetsytan: "Grok Link" -> "Grok_x20Link"."""
    return name.replace(" ", "_x20")


def item(name):
    return "net.vectorworks.workspaceitem.menuitem." + universal(name)


def vsm_src(name):
    return os.path.join(HERE, "vectorworks", name + ".vsm")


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


def add_menu_items(text, names=COMMANDS):
    """Arbetsytans XML med kommandona i Tools-menyn, eller None om alla redan finns.
    Varje kommando hamnar efter det förra (det första efter Migration Manager,
    annars sist i menyn). Radslut och indrag följer filen. Löpnumret
    (ResourceManagerID) blir det högsta i filen + 1; Vectorworks numrerar om när den sparar."""
    # Radslutet som de flesta rader har (Migration Manager lämnar blandade radslut).
    nl = "\r\n" if text.count("\r\n") * 2 > text.count("\n") else "\n"
    changed = False
    anchor = AFTER
    for name in names:
        tag = "<%s/>" % item(name)
        start = text.find("<%s>" % TOOLS_MENU)
        if start < 0:
            raise InstallError("Hittar inte Tools-menyn i arbetsytan.")
        end = text.find("</%s>" % TOOLS_MENU, start)
        if text.find(tag, start, end) < 0:
            i = text.find(anchor, start, end)
            if i >= 0:
                indent = text[text.rfind(nl, 0, i) + len(nl):i]
                pos = i + len(anchor)
                text = text[:pos] + nl + indent + tag + text[pos:]
            else:  # sist i menyn
                j = text.rfind("</MenuItems>", start, end)
                line = text.rfind(nl, 0, j) + len(nl)
                text = text[:line] + text[line:j] + "  " + tag + nl + text[line:]
            changed = True
        anchor = tag

        if "<%s>" % item(name) not in text:
            ids = [int(x) for x in re.findall(r"<ResourceManagerID>(\d+)</ResourceManagerID>", text)]
            closing = nl + "  </MenuItems>"  # definitionerna ligger i den yttersta MenuItems
            k = text.rfind(closing)
            if k < 0:
                raise InstallError("Hittar inte menydefinitionerna i arbetsytan.")
            block = nl.join([
                "",
                "    <%s>" % item(name),
                "      <ResourceManagerID>%d</ResourceManagerID>" % (max(ids, default=0) + 1),
                "      <UniversalName>%s</UniversalName>" % universal(name),
                "    </%s>" % item(name),
            ])
            text = text[:k] + block + text[k:]
            changed = True
    return text if changed else None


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

    result = {"vectorworks": year, "commands": COMMANDS, "plugins": [], "changed": [], "warnings": []}
    copy = []
    for name in COMMANDS:
        src = vsm_src(name)
        if not os.path.isfile(src):
            raise InstallError("%s saknas." % src)
        dst = os.path.join(udir, "Plug-ins", name + ".vsm")
        result["plugins"].append(dst)
        if not (os.path.isfile(dst) and filecmp.cmp(src, dst, shallow=False)):
            copy.append((src, dst))
        if _vsm_points_here(src) is False:
            result["warnings"].append(
                "%s.vsm pekar inte på %s. Ändra raden i Plug-in Manager "
                "(Tools > Plug-ins > Plug-in Manager > %s > Edit Script) "
                "och kopiera sedan filen till vectorworks-mappen." % (name, LISTENER, name))

    ws_user = os.path.join(udir, "Workspaces", workspace + ".vww")
    result["workspace"] = ws_user
    ws_from = ws_user if os.path.isfile(ws_user) else os.path.join(program_dir(year), "Workspaces", workspace + ".vww")
    if not os.path.isfile(ws_from):
        raise InstallError("Arbetsytan %s finns inte för Vectorworks %d." % (workspace, year))
    old = _read(ws_from)
    new = add_menu_items(old)
    need_ws = new is not None or ws_from != ws_user

    # Vectorworks startar med den arbetsyta som står i inställningarna. Efter en
    # migrering är det ofta originalet i Program Files, inte kopian med kommandona.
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
                "Vectorworks %d använder arbetsytan %s, men kommandona lades i %s. Kör install "
                "--workspace %s, eller välj Tools > Workspaces > %s i Vectorworks."
                % (year, current, workspace, os.path.splitext(os.path.basename(current))[0], workspace))

    if not (copy or need_ws or prefs_new is not None):
        result["status"] = "redan installerat"
        return result
    if running(year):
        raise InstallError("Stäng Vectorworks %d först. Nästa start laddar kommandona." % year)

    stamp = time.strftime("%Y%m%d-%H%M%S")
    for src, dst in copy:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        result["changed"].append(os.path.basename(dst))
    if need_ws:
        os.makedirs(os.path.dirname(ws_user), exist_ok=True)
        if os.path.isfile(ws_user):
            result["backup"] = ws_user + ".fore-vwlink-" + stamp
            shutil.copy2(ws_user, result["backup"])
        with open(ws_user, "w", encoding="utf-8", newline="") as f:
            f.write(new if new is not None else old)
        result["changed"].append("workspace")
    if prefs_new is not None:
        shutil.copy2(prefs, prefs + ".fore-vwlink-" + stamp)
        with open(prefs, "w", encoding="utf-8", newline="") as f:
            f.write(prefs_new)
        result["changed"].append("preferences")
    result["status"] = "installerat: starta Vectorworks %d och välj Tools > Grok Link eller Claude Link" % year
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
