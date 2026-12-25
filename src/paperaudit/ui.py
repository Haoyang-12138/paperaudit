"""Local web interface (UI-01, v1): review a case without the command line.

Standard library only (http.server); binds to 127.0.0.1. Pages:

- ``/``                 case overview: state.json, runs, needs.md
- ``/run/<name>``       findings of one run (open first) with evidence crops and decision buttons
- ``/authors``          confirm authors for expansion (investigate/authors.yaml)
- ``/candidates``       select candidate works (investigate/candidates.yaml)
- ``POST /rerun/<name>`` audit the run's PDF again into the same folder (only a PDF inside the
  case; agent off), so recorded decisions take effect; posts from another origin are refused

Decisions are appended to the run's review_decision.jsonl exactly as ``paperaudit review
decide`` does; they apply on the next run. Paper text shown here is escaped, never rendered.
"""

from __future__ import annotations

import html
import json
import math
import re
import subprocess
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import yaml

from .review.triage import DECISIONS, record_decision

CSS = """body{font:14px/1.45 system-ui,sans-serif;max-width:1100px;margin:24px auto;padding:0 16px;
color:#222}a{color:#0b57d0}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid
#ddd;padding:6px;text-align:left;vertical-align:top}.f{border:1px solid #ddd;border-radius:6px;
padding:10px 12px;margin:10px 0}.sev-critical{border-left:5px solid #b00}.sev-major{border-left:5px
solid #e67700}.sev-minor{border-left:5px solid #999}.muted{color:#777}img{max-width:100%;
border:1px solid #eee;margin:4px 0}button{margin-right:6px}pre{white-space:pre-wrap;background:#f6f6f6;
padding:8px}table.rows{border-collapse:collapse;margin:6px 0}table.rows td,table.rows th{border:1px solid #ccc;padding:2px 6px;font-size:12px}table.rows td.same{background:#fde68a}
.side{display:flex;gap:8px;flex-wrap:wrap}.side img{max-width:49%}
.flicker{position:relative;display:inline-block}.flicker img{display:block;max-width:100%}
.flicker img.b{position:absolute;top:0;left:0;visibility:hidden}.flicker.alt img.b{visibility:visible}
"""
OPEN = {"candidate", "confirmed_inconsistency", "insufficient_evidence"}


def e(x: Any) -> str:
    return html.escape(str(x if x is not None else ""))


def page(title: str, body: str) -> bytes:
    nav = '<p><a href="/">case</a> · <a href="/authors">authors</a> · ' \
          '<a href="/candidates">candidates</a></p>'
    return (f"<!doctype html><meta charset=utf-8><title>{e(title)}</title><style>{CSS}</style>"
            f"{nav}<h1>{e(title)}</h1>{body}{COMPARE_JS}").encode()


def runs(case: Path) -> list[Path]:
    work = case / "work"
    return sorted(p.parent for p in work.glob("*/findings.json")) if work.is_dir() else []


def load_findings(run: Path) -> list[dict[str, Any]]:
    data = json.loads((run / "findings.json").read_text("utf-8"))
    return list(data["findings"] if isinstance(data, dict) else data)


def overview(case: Path) -> bytes:
    st = case / "state.json"
    state = json.loads(st.read_text("utf-8")) if st.exists() else {}
    rows = []
    for r in runs(case):
        fs = load_findings(r)
        n_open = sum(f.get("status") in OPEN for f in fs)
        rows.append(f'<tr><td><a href="/run/{urllib.parse.quote(r.name)}">{e(r.name)}</a></td>'
                    f"<td>{n_open}</td><td>{len(fs)}</td></tr>")
    needs = (case / "needs.md").read_text("utf-8") if (case / "needs.md").exists() else ""
    body = (f"<p>status: <b>{e(state.get('status', 'not run'))}</b> · publication status: "
            f"{e(state.get('publication_status', '—'))}</p>"
            "<table><tr><th>run</th><th>open</th><th>all findings</th></tr>"
            + "".join(rows) + "</table>"
            + (f"<h2>Needed files</h2><pre>{e(needs)}</pre>" if needs else ""))
    return page(f"Case {case.name}", body)


CURVE_ID = re.compile(r"(Fig(?:ure)?\.? ?S?\d+[^,\s]*/\S+|Fig(?:ure)?\.? ?S?\d+:p\d+:c\d+)")


def curve_index(run: Path) -> dict[str, dict[str, Any]]:
    p = run / "curves.json"
    if not p.exists():
        return {}
    return {c["id"]: c for fig in json.loads(p.read_text("utf-8")) for c in fig.get("curves", [])
            if c.get("points")}


def overlay_svg(curves: list[dict[str, Any]], highlight: list[float] | None = None) -> str:
    """Two (or more) curves on shared axes (log where both are log), as inline SVG (UI-02)."""
    colours = ["#0b57d0", "#d93025", "#188038", "#e37400"]
    logx = all(c.get("x_scale") == "log" for c in curves)
    logy = all(c.get("y_scale") == "log" for c in curves)

    def tx(v: float, log: bool) -> float | None:
        if log:
            return math.log10(v) if v > 0 else None
        return v

    pts: list[list[tuple[float, float]]] = []
    for c in curves:
        row = []
        for x, y in c["points"]:
            px, py = tx(x, logx), tx(y, logy)
            if px is not None and py is not None:
                row.append((px, py))
        pts.append(row)
    flat = [p for ps in pts for p in ps]
    if not flat:
        return ""
    x0, x1 = min(p[0] for p in flat), max(p[0] for p in flat)
    y0, y1 = min(p[1] for p in flat), max(p[1] for p in flat)
    W, H, m = 520, 260, 30
    sx = (W - 2 * m) / ((x1 - x0) or 1)
    sy = (H - 2 * m) / ((y1 - y0) or 1)
    out = [f'<svg width="{W}" height="{H}" style="border:1px solid #eee">']
    hx = {round(tx(v, logx) or 0, 3) for v in highlight or [] if v > 0 or not logx}
    for k, ps in enumerate(pts):
        col = colours[k % len(colours)]
        xy = [(m + (x - x0) * sx, H - m - (y - y0) * sy) for x, y in ps]
        out.append('<polyline fill="none" stroke-width="1" stroke="{}" points="{}"/>'.format(
            col, " ".join(f"{a:.1f},{b:.1f}" for a, b in xy)))
        for (a, b), (x, _) in zip(xy, ps, strict=True):
            big = round(x, 3) in hx
            out.append(f'<circle cx="{a:.1f}" cy="{b:.1f}" r="{5 if big else 3}" fill="{col}" '
                       f'fill-opacity="{0.9 if big else 0.5}"/>')
        out.append(f'<text x="{m + 4}" y="{14 + 14 * k}" fill="{col}" font-size="11">'
                   f'{e(curves[k]["id"])}</text>')
    out.append(f'<text x="{m}" y="{H - 8}" font-size="10" fill="#777">x {"log" if logx else "lin"}'
               f' · y {"log" if logy else "lin"} · large dots: coinciding x</text></svg>')
    return "".join(out)


def run_page(case: Path, name: str) -> bytes:
    run = case / "work" / name
    fs = load_findings(run)
    cidx = curve_index(run)
    fs.sort(key=lambda f: (f.get("status") not in OPEN,
                           ["critical", "major", "minor", "info"].index(f.get("severity", "info"))
                           if f.get("severity") in ("critical", "major", "minor", "info") else 4))
    out = []
    for f in fs:
        fid = f.get("finding_id", "")
        crops = sorted((run / "evidence").glob(f"{fid}_*.png"))
        imgs = "".join(f'<img src="/evidence/{urllib.parse.quote(name)}/{urllib.parse.quote(p.name)}">'
                       for p in crops)
        if len(crops) >= 2:
            imgs += compare_block(name, fid, crops[0].name, crops[1].name)
        anchors = "<br>".join(f"{e(a.get('locator'))}"
                              + (f' <span class=muted>“{e(a.get("verbatim", "")[:200])}”</span>'
                                 if a.get("verbatim") else "") for a in f.get("anchors", []))
        imgs = table_rows_block(run, f.get("anchors", [])) + imgs
        review = (f.get("human_review") or {}).get("decision")
        if str(f.get("detector", "")).startswith(("dup.curves", "corpus")):
            ids = [m.group(1) for a in f.get("anchors", [])
                   for m in [CURVE_ID.search(a.get("locator", ""))] if m]
            cs = [cidx[i] for i in ids if i in cidx]
            if len(cs) >= 2:
                imgs = overlay_svg(cs, (f.get("extra") or {}).get("x")) + imgs
        buttons = "".join(
            f'<button name=decision value="{d}">{d}</button>' for d in sorted(DECISIONS))
        out.append(
            f'<div class="f sev-{e(f.get("severity"))}"><b>{e(fid)}</b> · {e(f.get("detector"))}'
            f" · {e(f.get('severity'))} · <i>{e(f.get('status'))}</i>"
            + (f" · reviewed: <b>{e(review)}</b>" if review else "")
            + f"<p>{e(f.get('observed'))}</p><p class=muted>expected: {e(f.get('expected'))}</p>"
            f"<p>{anchors}</p>"
            f"<p class=muted>benign tried: {e('; '.join(f.get('benign_explanations_tried', [])))}"
            f"<br>missing: {e('; '.join(f.get('missing', [])))}</p>{imgs}"
            f'<form method=post action="/decide/{urllib.parse.quote(name)}/{e(fid)}">'
            f'<input name=note placeholder="note" size=50> {buttons}</form></div>')
    rerun = (f'<form method=post action="/rerun/{urllib.parse.quote(name)}">'
             "<button>re-run with recorded decisions</button></form>"
             if rerun_command(case, run) else "")
    return page(f"Run {name}", "<p class=muted>Decisions apply on the next run.</p>" + rerun
                + "".join(out))


COMPARE_JS = """<script>
document.querySelectorAll('.flicker').forEach(function (el) {
  var t = null;
  el.addEventListener('mouseenter', function () {
    t = setInterval(function () { el.classList.toggle('alt'); }, 500);
  });
  el.addEventListener('mouseleave', function () { clearInterval(t); el.classList.remove('alt'); });
});
</script>"""


def rerun_command(case: Path, run: Path) -> list[str] | None:
    """The command that audits this run's PDF again into the same folder, or None when the PDF
    recorded in its report is missing or lies outside the case (the UI never runs anything on
    a path it was not given)."""
    rep = run / "report" / "report.json"
    if not rep.exists():
        return None
    pdf = Path(str(json.loads(rep.read_text("utf-8")).get("pdf") or ""))
    if not pdf.is_absolute():
        pdf = case / pdf
    pdf = pdf.resolve()
    if not (pdf.is_file() and pdf.suffix.lower() == ".pdf" and pdf.is_relative_to(case.resolve())):
        return None
    code = ("import sys; from paperaudit.cli import main; "
            "sys.argv = ['paperaudit', 'run', sys.argv[1], '--out', sys.argv[2], "
            "'--agent', 'off']; main()")
    return [sys.executable, "-c", code, str(pdf), str(run)]


def start_rerun(case: Path, run: Path) -> str:
    cmd = rerun_command(case, run)
    if cmd is None:
        return "cannot re-run: the report names no PDF inside this case"
    (run / "logs").mkdir(exist_ok=True)
    log = (run / "logs" / "rerun.log").open("w", encoding="utf-8")
    subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    return "re-run started; reload this page when it finishes (log: logs/rerun.log)"


ROW_LOC = re.compile(r"^(.*?), row (['\"])(.*?)\2")


def table_rows_block(run: Path, anchors: list[dict[str, Any]]) -> str:
    """The table rows a finding points at, side by side under a shared header, with cells
    that differ between the rows marked (equal cells are what a repeat finding is about)."""
    tp = run / "tables.json"
    if not tp.exists():
        return ""
    try:
        data = json.loads(tp.read_text("utf-8"))
    except ValueError:
        return ""
    tables = {t.get("id"): t for t in (data if isinstance(data, list) else data.get("tables", []))}
    picked: list[tuple[str, dict[str, Any], dict[str, Any]]] = []
    for a in anchors:
        m = ROW_LOC.match(str(a.get("locator", "")))
        t = tables.get(m.group(1)) if m else None
        if not (m and t):
            continue
        row = next((r for r in t.get("rows", []) if r.get("key") == m.group(3)), None)
        if row is not None and all(row is not q for _, _, q in picked):
            picked.append((m.group(1), t, row))
    if len(picked) < 2:
        return ""
    width = max(len(r.get("cells", [])) for _, _, r in picked)
    head = picked[0][1].get("columns", [])
    raws = [[str(c.get("raw", "")) for c in r.get("cells", [])] + [""] * width for _, _, r in picked]
    body = ""
    for (tid, _, r), cells in zip(picked, raws, strict=True):
        tds = "".join(
            f'<td class="{"same" if all(len(o) > j and o[j] == cells[j] for o in raws) else "diff"}">'
            f"{e(cells[j])}</td>" for j in range(1, width))
        body += f"<tr><th>{e(tid)} · {e(r.get('key'))}</th>{tds}</tr>"
    hdr = "".join(f"<th>{e(h)}</th>" for h in list(head)[1:width])
    return (f'<table class=rows><tr><th></th>{hdr}</tr>{body}</table>'
            '<p class=muted>shaded: equal in every row shown</p>')


def compare_block(run: str, fid: str, a: str, b: str) -> str:
    """UI-02: the first two evidence crops side by side, a flicker view (hover to alternate)
    and a pixel difference computed by the server."""
    ra, rb = urllib.parse.quote(run), urllib.parse.quote
    src_a, src_b = f"/evidence/{ra}/{rb(a)}", f"/evidence/{ra}/{rb(b)}"
    return (f'<details class=cmp><summary>compare the two crops</summary>'
            f'<div class=side><img src="{src_a}"><img src="{src_b}"></div>'
            f'<p class=muted>flicker (hover):</p>'
            f'<div class=flicker><img class=a src="{src_a}"><img class=b src="{src_b}"></div>'
            f'<p class=muted>difference |A − B| (black = identical):</p>'
            f'<img src="/diff/{ra}/{rb(a)}/{rb(b)}"></details>')


def diff_png(a: Path, b: Path) -> bytes:
    """|A − B| of two crops, B resized to A; amplified so small differences show."""
    import io

    from PIL import Image, ImageChops

    ia = Image.open(a).convert("RGB")
    ib = Image.open(b).convert("RGB").resize(ia.size)
    d = ImageChops.difference(ia, ib).point(lambda v: min(255, v * 4))
    buf = io.BytesIO()
    d.save(buf, "PNG")
    return buf.getvalue()


def authors_page(case: Path) -> bytes:
    p = case / "investigate" / "authors.yaml"
    if not p.exists():
        return page("Authors", "<p>Run <code>paperaudit investigate authors</code> first.</p>")
    data = yaml.safe_load(p.read_text("utf-8")) or {}
    rows = "".join(
        f"<tr><td>{e(a.get('name'))}</td><td>{e(a.get('position'))}</td>"
        f"<td>{e(a.get('orcid'))}</td><td>{e('; '.join(a.get('affiliations') or []))}</td>"
        f'<td><input type=checkbox name="c{i}" {"checked" if a.get("confirmed") else ""}></td></tr>'
        for i, a in enumerate(data.get("authors", [])))
    return page("Authors", "<p>Confirm only people you have checked are the same person.</p>"
                "<form method=post action=/authors><table><tr><th>name</th><th>position</th>"
                "<th>ORCID</th><th>affiliations</th><th>confirmed</th></tr>" + rows
                + "</table><button>save</button></form>")


def candidates_page(case: Path) -> bytes:
    p = case / "investigate" / "candidates.yaml"
    if not p.exists():
        return page("Candidates", "<p>Run <code>paperaudit investigate candidates</code> "
                    "(needs an X1/X4 trigger).</p>")
    data = yaml.safe_load(p.read_text("utf-8")) or {}
    trig = "; ".join(f"{t.get('rule')}: {t.get('reason')}" for t in data.get("triggers") or [])
    rows = "".join(
        f"<tr><td>{e(c.get('relation'))}</td><td>{e(c.get('tier'))}</td><td>{e(c.get('year'))}"
        f"</td><td>{e(c.get('title'))}<br><span class=muted>{e('; '.join(c.get('reasons', [])))}"
        f"</span></td><td>{e(c.get('doi'))}</td>"
        f'<td><input type=checkbox name="s{i}" {"checked" if c.get("selected") else ""}></td></tr>'
        for i, c in enumerate(data.get("candidates", [])))
    return page("Candidates", f"<p>Triggers: {e(trig)} · budget {e(data.get('budget'))}</p>"
                "<form method=post action=/candidates><table><tr><th>relation</th><th>tier</th>"
                "<th>year</th><th>title</th><th>DOI</th><th>select</th></tr>" + rows
                + "</table><button>save</button></form>")


def save_checks(path: Path, list_key: str, flag: str, prefix: str, form: dict[str, Any],
                limit: int | None = None) -> str:
    data = yaml.safe_load(path.read_text("utf-8")) or {}
    items = data.get(list_key, [])
    for i, it in enumerate(items):
        it[flag] = f"{prefix}{i}" in form
    n = sum(bool(it.get(flag)) for it in items)
    if limit is not None and n > limit:
        return f"{n} selected, budget is {limit}: not saved"
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), "utf-8")
    return f"saved ({n} {flag})"


def make_handler(case: Path) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def _send(self, body: bytes, ctype: str = "text/html; charset=utf-8",
                  code: int = 200) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _redirect(self, to: str) -> None:
            self.send_response(303)
            self.send_header("Location", to)
            self.end_headers()

        def log_message(self, *args: Any) -> None:   # quiet
            return

        def do_GET(self) -> None:
            path = urllib.parse.unquote(urllib.parse.urlparse(self.path).path)
            parts = [p for p in path.split("/") if p]
            try:
                if not parts:
                    return self._send(overview(case))
                if parts[0] == "run" and len(parts) == 2:
                    return self._send(run_page(case, parts[1]))
                if parts[0] == "authors":
                    return self._send(authors_page(case))
                if parts[0] == "candidates":
                    return self._send(candidates_page(case))
                if parts[0] == "diff" and len(parts) == 4:
                    ev = (case / "work" / parts[1] / "evidence").resolve()
                    fa, fb = (ev / parts[2]).resolve(), (ev / parts[3]).resolve()
                    if all(f.is_relative_to(case.resolve()) and f.suffix == ".png" and f.exists()
                           for f in (fa, fb)):
                        return self._send(diff_png(fa, fb), "image/png")
                if parts[0] == "evidence" and len(parts) == 3:
                    f = (case / "work" / parts[1] / "evidence" / parts[2]).resolve()
                    if f.is_relative_to(case.resolve()) and f.suffix == ".png" and f.exists():
                        return self._send(f.read_bytes(), "image/png")
            except (OSError, ValueError, KeyError) as exc:
                return self._send(page("Error", f"<pre>{e(exc)}</pre>"), code=500)
            self._send(page("Not found", ""), code=404)

        def do_POST(self) -> None:
            n = int(self.headers.get("Content-Length") or 0)
            form = {k: v[0] for k, v in urllib.parse.parse_qs(
                self.rfile.read(n).decode()).items()}
            parts = [p for p in urllib.parse.unquote(self.path).split("/") if p]
            origin = self.headers.get("Origin")
            host = f"http://{self.headers.get('Host', '')}"
            if origin and origin != host:      # a form posted from another site
                return self._send(page("Forbidden", ""), code=403)
            try:
                if parts[0] == "rerun" and len(parts) == 2:
                    run = case / "work" / parts[1]
                    if run.resolve().is_relative_to(case.resolve()) and run.is_dir():
                        return self._send(page("Re-run", f"<p>{e(start_rerun(case, run))}</p>"
                                               f'<p><a href="/run/{urllib.parse.quote(parts[1])}"'
                                               ">back</a></p>"))
                if parts[0] == "decide" and len(parts) == 3:
                    run = case / "work" / parts[1]
                    if run.resolve().is_relative_to(case.resolve()) and run.is_dir():
                        record_decision(run, parts[2], form.get("decision", ""),
                                        form.get("note", ""))
                    return self._redirect(f"/run/{urllib.parse.quote(parts[1])}")
                if parts[0] == "authors":
                    save_checks(case / "investigate" / "authors.yaml", "authors", "confirmed",
                                "c", form)
                    return self._redirect("/authors")
                if parts[0] == "candidates":
                    p = case / "investigate" / "candidates.yaml"
                    budget = (yaml.safe_load(p.read_text("utf-8")) or {}).get("budget")
                    msg = save_checks(p, "candidates", "selected", "s", form, budget)
                    return self._send(page("Candidates", f"<p>{e(msg)}</p>"
                                           '<p><a href="/candidates">back</a></p>'))
            except (OSError, ValueError, KeyError, IndexError) as exc:
                return self._send(page("Error", f"<pre>{e(exc)}</pre>"), code=400)
            self._send(page("Not found", ""), code=404)

    return Handler


def serve(case: Path, port: int = 8765) -> None:
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(case))
    print(f"paper-audit UI for {case} on http://127.0.0.1:{port}  (Ctrl-C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
