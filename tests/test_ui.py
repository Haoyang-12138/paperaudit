from __future__ import annotations

import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

import yaml

from paperaudit.ui import make_handler


def test_ui_pages_and_decision(tmp_path):
    run = tmp_path / "work" / "main"
    run.mkdir(parents=True)
    (run / "findings.json").write_text(json.dumps({"findings": [{
        "finding_id": "F-1", "detector": "x.v1", "severity": "major", "status": "candidate",
        "observed": "<script>alert(1)</script>", "anchors": [{"locator": "Table 1"}]}]}))
    inv = tmp_path / "investigate"
    inv.mkdir()
    (inv / "candidates.yaml").write_text(yaml.safe_dump(
        {"budget": 1, "candidates": [{"doi": "10.5555/a"}, {"doi": "10.5555/b"}]}))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(tmp_path))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        body = urllib.request.urlopen(base + "/run/main").read().decode()
        assert "&lt;script&gt;" in body and "<script>alert" not in body
        data = urllib.parse.urlencode({"decision": "false_positive", "note": "ok"}).encode()
        urllib.request.urlopen(base + "/decide/main/F-1", data=data).read()
        line = json.loads((run / "review_decision.jsonl").read_text().splitlines()[0])
        assert line["finding"] == "F-1" and line["decision"] == "false_positive"
        over = urllib.parse.urlencode({"s0": "on", "s1": "on"}).encode()
        assert "budget is 1" in urllib.request.urlopen(base + "/candidates", data=over).read().decode()
        assert urllib.request.urlopen(base + "/").status == 200
    finally:
        srv.shutdown()


def test_overlay_svg():
    from paperaudit.ui import overlay_svg

    a = {"id": "Fig. 1/r0/s0", "x_scale": "log", "y_scale": "log",
         "points": [[1, 1e-13], [10, 1e-14], [100, 1e-15]]}
    b = dict(a, id="Fig. 2/r0/s0")
    svg = overlay_svg([a, b], [10.0])
    assert svg.startswith("<svg") and svg.count("<circle") == 6 and 'r="5"' in svg


def test_compare_view_and_diff(tmp_path):
    from PIL import Image

    run = tmp_path / "work" / "main"
    (run / "evidence").mkdir(parents=True)
    (run / "findings.json").write_text(json.dumps({"findings": [{
        "finding_id": "F-2", "detector": "dup.images_intra.v1", "severity": "major",
        "status": "candidate", "observed": "two images", "anchors": []}]}))
    Image.new("RGB", (40, 30), (200, 10, 10)).save(run / "evidence" / "F-2_p1.png")
    Image.new("RGB", (40, 30), (200, 10, 50)).save(run / "evidence" / "F-2_p2.png")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(tmp_path))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        body = urllib.request.urlopen(base + "/run/main").read().decode()
        assert "compare the two crops" in body and "/diff/main/F-2_p1.png/F-2_p2.png" in body
        png = urllib.request.urlopen(base + "/diff/main/F-2_p1.png/F-2_p2.png").read()
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        try:
            urllib.request.urlopen(base + "/diff/main/..%2F..%2Fx.png/F-2_p2.png")
            raise AssertionError("traversal served")
        except urllib.error.HTTPError as exc:
            assert exc.code == 404
    finally:
        srv.shutdown()


def test_rerun_only_for_pdfs_inside_the_case(tmp_path):
    from paperaudit.ui import rerun_command

    run = tmp_path / "work" / "main"
    (run / "report").mkdir(parents=True)
    pdf = tmp_path / "inbox" / "p.pdf"
    pdf.parent.mkdir()
    pdf.write_bytes(b"%PDF-1.4\n")
    (run / "report" / "report.json").write_text(json.dumps({"pdf": str(pdf)}))
    cmd = rerun_command(tmp_path, run)
    assert cmd is not None and cmd[-2:] == [str(pdf.resolve()), str(run)]
    outside = tmp_path.parent / "elsewhere.pdf"
    outside.write_bytes(b"%PDF-1.4\n")
    (run / "report" / "report.json").write_text(json.dumps({"pdf": str(outside)}))
    assert rerun_command(tmp_path, run) is None


def test_cross_site_post_rejected(tmp_path):
    (tmp_path / "work" / "main").mkdir(parents=True)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(tmp_path))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        req = urllib.request.Request(base + "/rerun/main", data=b"",
                                     headers={"Origin": "http://evil.example"})
        try:
            urllib.request.urlopen(req)
            raise AssertionError("expected 403")
        except urllib.error.HTTPError as exc:
            assert exc.code == 403
        body = urllib.request.urlopen(base + "/rerun/main", data=b"").read().decode()
        assert "cannot re-run" in body
    finally:
        srv.shutdown()


def test_table_rows_side_by_side(tmp_path):
    from paperaudit.ui import table_rows_block

    run = tmp_path / "work" / "main"
    run.mkdir(parents=True)
    t = {"id": "Table 1", "columns": ["Method", "PSNR", "SSIM"],
         "rows": [{"key": "A", "cells": [{"raw": "A"}, {"raw": "33.14"}, {"raw": "0.912"}]},
                  {"key": "B", "cells": [{"raw": "B"}, {"raw": "33.14"}, {"raw": "0.915"}]}]}
    (run / "tables.json").write_text(json.dumps([t]))
    html = table_rows_block(run, [{"locator": "Table 1, row 'A', col 'PSNR'"},
                                  {"locator": "Table 1, row 'B', col 'PSNR'"}])
    assert "Table 1 · A" in html and "Table 1 · B" in html
    assert '<td class="same">33.14</td>' in html and '<td class="diff">0.912</td>' in html
    assert table_rows_block(run, [{"locator": "Fig. 2"}]) == ""
