"""vwlink: styr en öppen Vectorworks-ritning (2026 och senare) från kommandoraden.

Kör `py -3 vwlink.py <kommando>`. Svaret är JSON på stdout:
{"ok": true, "value": ...} eller {"ok": false, "error": ...}.

Kräver att lyssnaren är igång i Vectorworks: Tools > Grok Link eller Claude Link
(båda menykommandona kör vectorworks\\vwlink_listen.py). Den tar jobb ur %USERPROFILE%\\.vwlink.
`install` lägger in båda kommandona i en ny Vectorworks-version.

Exitkoder: 0 ok, 1 jobbet gav fel, 2 Vectorworks lyssnar inte eller svarade inte.
"""

import argparse
import json
import os
import random
import sys
import time

VERSION = "1.1"
PROTOCOL = 1  # samma som PROTOCOL i vectorworks/vwlink_listen.py; höj båda när lyssnaren ändras
ROOT = os.path.join(os.path.expanduser("~"), ".vwlink")
JOBS = os.path.join(ROOT, "jobs")
RESULTS = os.path.join(ROOT, "results")
HEARTBEAT = os.path.join(ROOT, "listener.json")
LISTENER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vectorworks", "vwlink_listen.py")
OLD_LISTENER = (
    "Lyssnaren i Vectorworks är en annan version (protokoll %s, CLI:t vill ha %s). "
    "Be användaren trycka Stop och sedan välja Tools > Grok Link (eller Claude Link) igen."
)
NOT_LISTENING = (
    "Vectorworks lyssnar inte. Be användaren starta kopplingen i Vectorworks: "
    "Tools > Grok Link eller Tools > Claude Link (eller Tools > Plug-ins > Run Script... och välj " + LISTENER + "). "
    "Fönstret ska vara öppet medan du jobbar."
)

# Hjälpfunktioner som körs inne i Vectorworks (Python 3.9) före varje kommando.
PRELUDE = r'''
_KINDS = {2: "line", 3: "rectangle", 4: "oval", 5: "polygon", 6: "arc", 10: "text",
          11: "group", 15: "symbol", 21: "polyline", 86: "plugin"}

def _uuid(h):
    try:
        return vs.GetObjectUuid(h)
    except Exception:
        return None

def _find(uuid):
    h = vs.GetObjectByUuid(uuid)
    if not h:
        raise LookupError("Inget objekt med uuid %s i ritningen %s" % (uuid, vs.GetFName()))
    return h

def _layers():
    out, h = [], vs.FLayer()
    while h:
        out.append(h)
        h = vs.NextLayer(h)
    return out

def _is_design(layer):
    return vs.GetObjectVariableInt(layer, 154) == 1

def _walk(layer=None, deep=True):
    found = []
    def visit(h):
        while h:
            found.append(h)
            if deep and vs.GetTypeN(h) == 11:
                visit(vs.FInGroup(h))
            h = vs.NextObj(h)
    for lay in _layers():
        if _is_design(lay) and (not layer or vs.GetLName(lay) == layer):
            visit(vs.FInLayer(lay))
    return found

def _plugin(h):
    rec = vs.GetParametricRecord(h)
    return vs.GetName(rec) if rec else None

def _field_names(rec):
    return [vs.GetFldName(rec, i) for i in range(1, vs.NumFields(rec) + 1)]

def _record_values(h, rec, every=False, only=None):
    name, out = vs.GetName(rec), {}
    for f in _field_names(rec):
        if only and f not in only:
            continue
        v = vs.GetRField(h, name, f)
        if every or v not in ("", None):
            out[f] = v
    return out

def _records(h, every=False):
    out = {}
    for i in range(1, vs.NumRecords(h) + 1):
        rec = vs.GetRecord(h, i)
        out[vs.GetName(rec)] = _record_values(h, rec, every)
    return out

def _obj(h):
    t = vs.GetTypeN(h)
    d = {"uuid": _uuid(h), "type": t}
    if t in _KINDS:
        d["kind"] = _KINDS[t]
    n = vs.GetName(h)
    if n and n != "none":  # Vectorworks svarar "none" for objekt utan namn
        d["name"] = n
    d["class"] = vs.GetClass(h)
    d["layer"] = vs.GetLName(vs.GetLayer(h))
    p = _plugin(h)
    if p:
        d["plugin"] = p
    try:
        (x1, y1), (x2, y2) = vs.GetBBox(h)  # vanster-overst, hoger-nederst
        d["bbox"] = [round(x1, 3), round(y2, 3), round(x2, 3), round(y1, 3)]
    except Exception:
        pass
    if vs.Selected(h):
        d["selected"] = True
    if t in (15, 86):
        d["location"] = _location(h)
        d["rotation"] = vs.GetSymRot(h)
    return d

def _location(h):
    try:
        x, y, z = vs.GetSymLoc3D(h)
        return [round(x, 3), round(y, 3), round(z, 3)]
    except Exception:
        try:
            x, y = vs.GetSymLoc(h)
            return [round(x, 3), round(y, 3)]
        except Exception:
            return None
'''

COMMANDS = {
    "ping": r'''
result = {"document": vs.GetFName(), "vectorworks": list(vs.GetVersion()),
          "python": __import__("sys").version.split()[0], "cli": args["cli"]}
''',
    "info": r'''
u = vs.GetUnits()
act = vs.ActLayer()
result = {
    "document": vs.GetFName(),
    "path": vs.GetFPathName() if hasattr(vs, "GetFPathName") else None,
    "units": u[4],
    "units_per_inch": u[3],
    "active_layer": vs.GetLName(act) if act else None,
    "design_layers": [vs.GetLName(L) for L in _layers() if _is_design(L)],
    "sheet_layers": [vs.GetLName(L) for L in _layers() if not _is_design(L)],
    "classes": vs.ClassNum(),
    "objects": len(_walk()),
    "selected": sum(1 for h in _walk() if vs.Selected(h)),
}
''',
    "layers": r'''
act = vs.ActLayer()
result = []
for L in _layers():
    n, h = 0, vs.FInLayer(L)
    while h:
        n += 1
        h = vs.NextObj(h)
    result.append({"name": vs.GetLName(L), "kind": "design" if _is_design(L) else "sheet",
                   "visibility": vs.GetLVis(L), "active": L == act, "objects": n})
''',
    "classes": r'''
result = [vs.ClassList(i) for i in range(1, vs.ClassNum() + 1)]
''',
    "objects": r'''
out, total = [], 0
for h in _walk(args.get("layer"), deep=not args.get("shallow")):
    if args.get("selected") and not vs.Selected(h):
        continue
    if args.get("cls") and vs.GetClass(h) != args["cls"]:
        continue
    if args.get("plugin") and _plugin(h) != args["plugin"]:
        continue
    if args.get("type") is not None and vs.GetTypeN(h) != args["type"]:
        continue
    total += 1
    if len(out) < args["limit"]:
        out.append(_obj(h))
result = {"count": total, "shown": len(out), "objects": out}
''',
    "fixtures": r'''
only = None if args["fields"] == ["all"] else set(args["fields"])
out = []
for h in _walk(args.get("layer")):
    if _plugin(h) != args["plugin"]:
        continue
    d = _obj(h)
    d["fields"] = _record_values(h, vs.GetParametricRecord(h), args.get("empty"), only)
    out.append(d)
result = {"count": len(out), "fixtures": out}
''',
    "get": r'''
h = _find(args["uuid"])
d = _obj(h)
d["records"] = _records(h, args.get("all"))
result = d
''',
    "set": r'''
h = _find(args["uuid"])
rec_name = args.get("record") or _plugin(h)
if not rec_name:
    raise ValueError("Objektet är inget plugin-objekt. Ange --record <postnamn>.")
rec = vs.GetObject(rec_name)
if not rec:
    raise LookupError("Posten %r finns inte i ritningen" % rec_name)
names = _field_names(rec)
missing = [f for f in args["values"] if f not in names]
if missing:
    raise KeyError("Fälten %s finns inte i %r. Fälten är: %s" % (missing, rec_name, names))
values = dict(args["values"])
if rec_name == "Lighting Device" and {"Universe", "DMX Address", "UniverseAddress"} & set(values):
    # Spotlight raknar senare (t.ex. vid sparning) fram Universe, DMX Address och
    # Absolute Address ur UniverseAddress. Satt alla fyra sa att de stammer.
    def cur(f):
        return values.get(f, vs.GetRField(h, rec_name, f))
    ua = values.get("UniverseAddress")
    if ua:
        u, _, a = ua.replace(".", "/").partition("/")
    else:
        u, a = cur("Universe"), cur("DMX Address")
    try:
        u, a = int(u or 0), int(a or 0)
    except ValueError:
        raise ValueError("Universe och DMX Address ska vara heltal, fick %r/%r" % (u, a))
    values.update({"Universe": str(u), "DMX Address": str(a), "UniverseAddress": "%d/%d" % (u, a),
                   "Absolute Address": str((u - 1) * 512 + a if u >= 1 else a)})
attached = [vs.GetName(vs.GetRecord(h, i)) for i in range(1, vs.NumRecords(h) + 1)]
if rec_name not in attached:
    vs.SetRecord(h, rec_name)
for f, v in values.items():
    vs.SetRField(h, rec_name, f, str(v))
vs.ResetObject(h)
result = {"uuid": args["uuid"], "record": rec_name,
          "values": {f: vs.GetRField(h, rec_name, f) for f in values}}
''',
    "select": r'''
vs.DSelectAll()
for u in args["uuids"]:
    vs.SetSelect(_find(u))
result = {"selected": len(args["uuids"])}
''',
    "move": r'''
for u in args["uuids"]:
    vs.HMove(_find(u), args["dx"], args["dy"])
result = {"moved": len(args["uuids"]), "dx": args["dx"], "dy": args["dy"]}
''',
    "save": r'''
ok = vs.SaveActiveDocument(args["path"])
result = {"saved": ok == 0, "rc": ok, "document": vs.GetFName(), "path": vs.GetFPathName()}
if ok != 0:
    raise RuntimeError("SaveActiveDocument svarade %r" % ok)
''',
    "publish": r'''
ok = vs.PublishSavedSet(args["set"], args["folder"])
if not ok:
    raise RuntimeError("Publiceringen %r gick inte. Finns den i ritningen (File > Publish)?" % args["set"])
result = {"published": args["set"], "folder": args["folder"]}
''',
    "vs-find": r'''
t = args["text"].lower()
result = sorted(n for n in dir(vs) if t in n.lower() and not n.startswith("_"))
''',
    "vs-help": r'''
f = getattr(vs, args["name"], None)
if f is None:
    raise AttributeError("vs.%s finns inte i Vectorworks %s" % (args["name"], vs.GetVersion()[0] + 1995))
result = (f.__doc__ or "").strip() or "(ingen dokumentation i Vectorworks)"
''',
}

WRITES = {"set", "select", "move", "run"}

# Spotlight-fälten som fixtures visar om inget annat anges.
KEY_FIELDS = ["Inst Type", "Symbol Name", "Fixture Mode", "Purpose", "Position", "Unit Number",
              "Channel", "Universe", "DMX Address", "UniverseAddress", "Absolute Address",
              "Num Channels", "Dimmer", "Circuit Number", "Color", "Template", "Wattage", "Focus"]


def _out(res, code):
    clean = {k: v for k, v in res.items() if v not in (None, "", [], {}) or k in ("ok", "value")}
    for k in ("id", "protocol", "seconds"):
        clean.pop(k, None)
    sys.stdout.write(json.dumps(clean, indent=1, ensure_ascii=True) + "\n")
    sys.exit(code)


def _fail(msg, code=2):
    _out({"ok": False, "error": msg}, code)


def _listening():
    try:
        with open(HEARTBEAT, encoding="utf-8") as f:
            beat = json.load(f)
    except (OSError, ValueError):
        return False
    if beat.get("protocol") != PROTOCOL:
        _fail(OLD_LISTENER % (beat.get("protocol"), PROTOCOL))
    if time.time() - beat.get("time", 0) < 5:
        return True
    try:  # ett långt jobb håller tillbaka hjärtslaget
        return any(n.endswith(".running") for n in os.listdir(JOBS))
    except OSError:
        return False


def _clean_old_results():
    """Svar som ingen hämtade (CLI:t gav upp) tas bort efter en timme."""
    try:
        for n in os.listdir(RESULTS):
            p = os.path.join(RESULTS, n)
            if time.time() - os.path.getmtime(p) > 3600:
                os.remove(p)
    except OSError:
        pass


def submit(code, args, redraw, timeout):
    if not _listening():
        _fail(NOT_LISTENING)
    os.makedirs(JOBS, exist_ok=True)
    _clean_old_results()
    job_id = "%d-%06x" % (time.time() * 1000, random.getrandbits(24))
    job = os.path.join(JOBS, job_id + ".json")
    with open(job + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"prelude": PRELUDE, "code": code, "args": args, "redraw": redraw,
                   "created": time.time(), "ttl": timeout}, f, ensure_ascii=False)
    os.replace(job + ".tmp", job)
    result = os.path.join(RESULTS, job_id + ".json")
    deadline = time.time() + timeout
    while time.time() < deadline:
        if os.path.exists(result):
            for _ in range(20):
                try:
                    with open(result, encoding="utf-8") as f:
                        res = json.load(f)
                    break
                except (OSError, ValueError):
                    time.sleep(0.05)
            else:
                _fail("Kunde inte läsa svaret " + result)
            os.remove(result)
            return res
        time.sleep(0.05)
    try:  # inte påbörjat: ta bort det så att det inte körs senare
        os.remove(job)
        _fail("Vectorworks tog inte jobbet inom %g s. Är fönstret Grok Link eller Claude Link öppet och "
              "utan någon annan dialog framför sig?" % timeout)
    except FileNotFoundError:
        _fail("Vectorworks kör fortfarande jobbet efter %g s. Svaret hamnar i %s."
              % (timeout, result))


def _value(text):
    for conv in (int, float):
        try:
            return conv(text)
        except ValueError:
            pass
    return text


def _pairs(items, what):
    out = {}
    for item in items or []:
        if "=" not in item:
            _fail("%s ska vara NAMN=VÄRDE, fick %r" % (what, item), 1)
        k, v = item.split("=", 1)
        out[k] = v
    return out


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--timeout", type=float, default=30, help="sekunder att vänta på Vectorworks (30)")
    p = argparse.ArgumentParser(prog="vwlink", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True, metavar="kommando")

    sub.add_parser("ping", parents=[common], help="Svarar Vectorworks? Ritning och version.")
    sub.add_parser("info", parents=[common], help="Ritningen: enheter, lager, antal objekt.")
    sub.add_parser("layers", parents=[common], help="Alla lager med synlighet och antal objekt.")
    sub.add_parser("classes", parents=[common], help="Alla klasser.")

    s = sub.add_parser("objects", parents=[common], help="Lista objekt (även inuti grupper).")
    s.add_argument("--layer")
    s.add_argument("--class", dest="cls")
    s.add_argument("--plugin", help="t.ex. 'Lighting Device'")
    s.add_argument("--type", type=int, help="vs.GetTypeN-nummer, t.ex. 3 = rektangel")
    s.add_argument("--selected", action="store_true")
    s.add_argument("--shallow", action="store_true", help="gå inte in i grupper")
    s.add_argument("--limit", type=int, default=500)

    s = sub.add_parser("fixtures", parents=[common], help="Spotlight-armaturer med position och fält.")
    s.add_argument("--layer")
    s.add_argument("--fields", default=",".join(KEY_FIELDS),
                   help="kommaseparerade fältnamn, eller 'all' för alla (standard: de viktigaste)")
    s.add_argument("--empty", action="store_true", help="ta med tomma fält")
    s.add_argument("--plugin", default="Lighting Device")

    s = sub.add_parser("get", parents=[common], help="Ett objekt med alla poster och fält.")
    s.add_argument("uuid")
    s.add_argument("--all", action="store_true", help="ta med tomma fält")

    s = sub.add_parser("set", parents=[common], help="Sätt fält: set UUID 'Channel=12' 'Color=L201'")
    s.add_argument("uuid")
    s.add_argument("values", nargs="+", metavar="FÄLT=VÄRDE")
    s.add_argument("--record", help="postens namn (standard: objektets plugin-post)")

    s = sub.add_parser("select", parents=[common], help="Markera objekten i Vectorworks.")
    s.add_argument("uuids", nargs="+")

    s = sub.add_parser("move", parents=[common], help="Flytta objekt: move DX DY UUID...")
    s.add_argument("dx", type=float)
    s.add_argument("dy", type=float)
    s.add_argument("uuids", nargs="+")

    s = sub.add_parser("run", parents=[common], help="Kör Python med `vs` i Vectorworks.")
    s.add_argument("file", nargs="?", help="en .py-fil, eller - för stdin")
    s.add_argument("-c", dest="code", help="koden direkt")
    s.add_argument("--arg", action="append", metavar="NAMN=VÄRDE", help="hamnar i dict:en `args`")

    s = sub.add_parser("save", parents=[common],
                       help="Spara ritningen som PATH (som Spara som: den öppna ritningen blir PATH).")
    s.add_argument("path")
    s.add_argument("--overwrite", action="store_true", help="skriv över en fil som finns")

    s = sub.add_parser("publish", parents=[common],
                       help="Kör en sparad publicering (File > Publish) till en mapp, t.ex. PDF.")
    s.add_argument("set", help="publiceringens namn i ritningen")
    s.add_argument("folder")

    s = sub.add_parser("vs-find", parents=[common], help="Sök vs-funktioner på namn.")
    s.add_argument("text")
    s = sub.add_parser("vs-help", parents=[common], help="Dokumentationen för en vs-funktion.")
    s.add_argument("name")

    s = sub.add_parser("install", help="Lägg in Grok Link och Claude Link i Vectorworks (standard: nyaste versionen).")
    s.add_argument("--year", type=int, help="t.ex. 2027")
    s.add_argument("--workspace", default="Spotlight", help="arbetsytans namn (Spotlight)")

    sub.add_parser("skill", help="Installera eller uppdatera Claude Code-skillen (claude-code/SKILL.md).")

    a = p.parse_args(argv)
    cmd, args = a.cmd, {}
    if cmd == "skill":
        import vwlink_install
        _out({"ok": True, "value": vwlink_install.install_skill()}, 0)
    if cmd == "install":
        import vwlink_install
        try:
            _out({"ok": True, "value": vwlink_install.install(a.year, a.workspace)}, 0)
        except vwlink_install.InstallError as e:
            _fail(str(e), 1)
    if cmd == "ping":
        args = {"cli": VERSION}
    if cmd == "objects":
        args = {"layer": a.layer, "cls": a.cls, "plugin": a.plugin, "type": a.type,
                "selected": a.selected, "shallow": a.shallow, "limit": a.limit}
    elif cmd == "fixtures":
        args = {"layer": a.layer, "empty": a.empty, "plugin": a.plugin,
                "fields": [f.strip() for f in a.fields.split(",") if f.strip()]}
    elif cmd == "get":
        args = {"uuid": a.uuid, "all": a.all}
    elif cmd == "set":
        args = {"uuid": a.uuid, "record": a.record, "values": _pairs(a.values, "Fält")}
    elif cmd == "select":
        args = {"uuids": a.uuids}
    elif cmd == "move":
        args = {"uuids": a.uuids, "dx": a.dx, "dy": a.dy}
    elif cmd in ("vs-find",):
        args = {"text": a.text}
    elif cmd == "vs-help":
        args = {"name": a.name}
    elif cmd == "save":
        path = os.path.abspath(a.path)
        if not path.lower().endswith(".vwx"):
            _fail("Filen ska sluta på .vwx", 1)
        if os.path.exists(path) and not a.overwrite:
            _fail("%s finns redan. Lägg till --overwrite om den ska skrivas över." % path, 1)
        args = {"path": path}
    elif cmd == "publish":
        folder = os.path.abspath(a.folder)
        os.makedirs(folder, exist_ok=True)
        args = {"set": a.set, "folder": folder}

    if cmd == "run":
        if a.code is not None:
            code = a.code
        elif a.file == "-":
            code = sys.stdin.read()
        elif a.file:
            try:
                with open(a.file, encoding="utf-8-sig") as f:
                    code = f.read()
            except OSError as e:
                _fail("Kan inte läsa %s: %s" % (a.file, e.strerror), 1)
        else:
            _fail("Ge en fil, - för stdin, eller -c KOD.", 1)
        args = {k: _value(v) for k, v in _pairs(a.arg, "--arg").items()}
    else:
        code = COMMANDS[cmd]

    res = submit(code, args, cmd in WRITES, a.timeout)
    _out(res, 0 if res.get("ok") else 1)


if __name__ == "__main__":
    main()
