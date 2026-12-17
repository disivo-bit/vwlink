# Grok Link: lyssnaren i Vectorworks 2026 (Python 3.9, bara standardbiblioteket).
#
# Starta: Tools > Plug-ins > Run Script... och valj den har filen.
# Ett litet fonster "Grok Link" oppnas. Sa lange det ar oppet hamtar det jobb
# fran %USERPROFILE%\.vwlink\jobs var 100:e ms, kor dem med `vs` och skriver
# svaret till %USERPROFILE%\.vwlink\results. Tryck Stop for att ta tillbaka
# ritningen.
#
# Varfor ett fonster: ett modalt dialogfonster med timer ar det enda rena
# Python-sattet att halla sig vid liv och anropa vs.* sakert pa Vectorworks
# huvudtrad. En Python-trad eller en busy-loop kan lasa Vectorworks.
#
# All logik for kommandona ligger i vwlink.py (CLI:t). Har kors bara kod.

import ast
import contextlib
import io
import json
import os
import time
import traceback

import vs

PROTOCOL = 1
ROOT = os.path.join(os.path.expanduser("~"), ".vwlink")
JOBS = os.path.join(ROOT, "jobs")
RESULTS = os.path.join(ROOT, "results")
HEARTBEAT = os.path.join(ROOT, "listener.json")
TICK_MS = 100
SETUP_DIALOG = 12255  # layoutdialogens "setup"-handelse


def _write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, default=repr, ensure_ascii=False)
    os.replace(tmp, path)


def _jsonable(value):
    try:
        json.dumps(value)
        return value
    except (TypeError, ValueError):
        return repr(value)


def _vw_year():
    try:
        return int(vs.GetVersion()[0]) + 1995  # 31 -> 2026
    except Exception:
        return 2026


def _execute(code, args, prelude=""):
    """Kor koden med `vs` och `args` (efter CLI:ts hjalpfunktioner). Svaret ar
    variabeln `result` om koden satter den, annars vardet av sista uttrycket."""
    scope = {"vs": vs, "args": args, "__name__": "__vwlink__"}
    if prelude:
        exec(compile(prelude, "<vwlink-prelude>", "exec"), scope)
    tree = ast.parse(code, "<vwlink>", "exec")
    last = None
    if tree.body and isinstance(tree.body[-1], ast.Expr):
        last = ast.Expression(tree.body.pop().value)
    exec(compile(tree, "<vwlink>", "exec"), scope)
    value = eval(compile(last, "<vwlink>", "eval"), scope) if last is not None else None
    if "result" in scope:
        value = scope["result"]
    return value


def _job_traceback(e):
    """Traceback utan lyssnarens egna rader: bara jobbets kod och vs-anropen."""
    tb = e.__traceback__
    while tb is not None and not tb.tb_frame.f_code.co_filename.startswith("<vwlink"):
        tb = tb.tb_next
    lines = traceback.format_exception(type(e), e, tb) if tb is not None else []
    return "".join(lines)[-4000:]


def _claim_oldest():
    try:
        names = sorted(n for n in os.listdir(JOBS) if n.endswith(".json"))
    except FileNotFoundError:
        return None
    for name in names:
        src = os.path.join(JOBS, name)
        dst = src[:-5] + ".running"
        try:
            os.replace(src, dst)
            return dst
        except OSError:  # CLI:t avbrot jobbet, eller filen ar last just nu
            continue
    return None


def run_one():
    """Kor det aldsta jobbet. Returnerar (jobbets id, ok) eller None."""
    claimed = _claim_oldest()
    if claimed is None:
        return None
    job_id = os.path.basename(claimed)[: -len(".running")]
    out = io.StringIO()
    started = time.time()
    res = {"id": job_id, "ok": False, "protocol": PROTOCOL}
    try:
        with open(claimed, encoding="utf-8") as f:
            job = json.load(f)
        if started - job.get("created", started) > job.get("ttl", 60):
            res["error"] = "Jobbet var f\u00f6r gammalt n\u00e4r Vectorworks hann ta det. Inget k\u00f6rdes."
            res["never_ran"] = True
        else:
            with contextlib.redirect_stdout(out):
                value = _execute(job["code"], job.get("args") or {}, job.get("prelude") or "")
            res["ok"] = True
            res["value"] = _jsonable(value)
            if job.get("redraw"):
                try:
                    vs.ReDrawAll()
                except Exception:
                    pass
    except BaseException as e:  # allt rapporteras, inget far stoppa Vectorworks
        res["error"] = "%s: %s" % (type(e).__name__, e)
        res["traceback"] = _job_traceback(e)
    res["stdout"] = out.getvalue()[-20000:]
    res["seconds"] = round(time.time() - started, 3)
    _write_json(os.path.join(RESULTS, job_id + ".json"), res)
    with contextlib.suppress(OSError):
        os.remove(claimed)
    return job_id, res["ok"]


def _identity():
    """Menykommandots namn ("Grok Link", "Claude Link") och vem det galler."""
    try:
        ok, name, _ = vs.GetPluginInfo()
    except Exception:
        ok, name = False, ""
    if ok and name:
        return name, (name[:-5] if name.endswith(" Link") else name)
    return "vwlink", "Agenten"  # startad med Run Script


def _beat(state):
    now = time.time()
    if now - state["beat"] < 1.0:
        return
    state["beat"] = now
    try:
        doc = vs.GetFName()
    except Exception:
        doc = ""
    _write_json(HEARTBEAT, {"protocol": PROTOCOL, "pid": os.getpid(), "since": state["since"],
                            "time": now, "document": doc, "jobs": state["ran"],
                            "vectorworks": _vw_year(), "command": state["command"]})


def listen():
    for d in (JOBS, RESULTS):
        os.makedirs(d, exist_ok=True)
    # Jobb som blev kvar fran en tidigare session ska inte koras nu.
    for name in os.listdir(JOBS):
        with contextlib.suppress(OSError):
            os.remove(os.path.join(JOBS, name))

    command, who = _identity()
    state = {"ran": 0, "errors": 0, "last": "", "beat": 0.0, "since": time.time(), "command": command}
    dialog = vs.CreateLayout(command, False, "Stop", "")
    vs.CreateStaticText(dialog, 4, "%s kan styra Vectorworks medan det h\u00e4r f\u00f6nstret \u00e4r \u00f6ppet." % who, 64)
    vs.CreateStaticText(dialog, 5, "Jobb: 0", 64)
    vs.CreateStaticText(dialog, 6, "Tryck Stop f\u00f6r att ta tillbaka ritningen.", 64)
    vs.SetFirstLayoutItem(dialog, 4)
    vs.SetBelowItem(dialog, 4, 5, 0, 0)
    vs.SetBelowItem(dialog, 5, 6, 0, 0)

    def label():
        text = "Jobb: %d" % state["ran"]
        if state["last"]:
            text += "  (senast: %s)" % state["last"]
        if state["errors"]:
            text += "  fel i lyssnaren: %d" % state["errors"]
        return text

    def handler(item, data):
        if item in (1, 2):
            return
        try:
            if item == SETUP_DIALOG:
                vs.RegisterDialogForTimerEvents(dialog, TICK_MS)
            _beat(state)
            done = run_one()
            if done:
                state["ran"] += 1
                state["last"] = "ok" if done[1] else "fel"
                vs.SetItemText(dialog, 5, label())
        except Exception as e:  # far aldrig lamna callbacken: den kors varje tick
            state["errors"] += 1
            state["last"] = "%s: %s" % (type(e).__name__, e)
            with contextlib.suppress(Exception):
                vs.SetItemText(dialog, 5, label())

    try:
        vs.RunLayoutDialog(dialog, handler)
    finally:
        with contextlib.suppress(Exception):
            vs.DeregisterDialogFromTimerEvents(dialog)
        with contextlib.suppress(OSError):
            os.remove(HEARTBEAT)


listen()
