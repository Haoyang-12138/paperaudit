from __future__ import annotations

import json

from paperaudit.models import Anchor, Category, Finding, Severity, Status
from paperaudit.review.triage import _excerpt


def _f(anchors: list[Anchor]) -> Finding:
    return Finding(finding_id="F-1", doc_id="d", category=Category.numeric_inconsistency,
                   status=Status.candidate, severity=Severity.minor, detector="x",
                   anchors=anchors, observed="o", expected="e")


def test_excerpt_centres_on_quotes() -> None:
    text = "TITLE PAGE " * 400 + "As seen in Fig. 9 the\nratio reaches 0.77 at high load. " + \
        "filler " * 800 + "Later we state a value of 0.81 for the same load."
    f = _f([Anchor(doc_id="d", locator="text citing Fig. 9",
                   verbatim="As seen in Fig. 9 the ratio reaches 0.77"),
            Anchor(doc_id="d", locator="text: value", verbatim="Later we state a value of 0.81")])
    ex = _excerpt(f, text, width=1200)
    assert "0.77" in ex and "0.81" in ex and len(ex) < 1400 and "As seen in Fig. 9" in ex
    assert _excerpt(_f([Anchor(doc_id="d", locator="nowhere", verbatim="")]), text, 50).startswith(
        "TITLE")


def test_stale_tasks_are_retired(tmp_path) -> None:
    from paperaudit.llm.tasks import TaskStore

    store = TaskStore(tmp_path)
    store.tasks.mkdir(parents=True)
    for tid in ("old-1", "old-2", "cur-1"):
        (store.tasks / f"{tid}.json").write_text(json.dumps({"id": tid, "schema": {}}))
    store.answers.mkdir(parents=True)
    store.answer_path("old-2").write_text("{}")
    store.requested = {"cur-1"}
    assert store.retire_unrequested() == 1
    assert [t["id"] for t in store.pending()] == ["cur-1"]
    assert (store.tasks / "stale" / "old-1.json").exists()


def test_excerpt_uses_anchor_pages_for_multi_page_issues() -> None:
    pages = {1: "TITLE " * 300, 4: "Methods: samples annealed at 600 K. " * 5,
             7: "Results: the peak shifts by 3 nm. " * 5}
    text = "\n".join(pages.values())
    f = _f([Anchor(doc_id="d", page=4, locator="agent issue, page 4", verbatim=""),
            Anchor(doc_id="d", page=7, locator="agent issue, page 7", verbatim="")])
    ex = _excerpt(f, text, width=1500, pages=pages)
    assert "[page 4]" in ex and "[page 7]" in ex and "annealed" in ex and "peak shifts" in ex
    assert "TITLE" not in ex
    assert _excerpt(f, text, width=200).startswith("TITLE")      # without pages: old fallback


def test_pass_key_changes_with_rules(monkeypatch) -> None:
    from importlib import resources

    from paperaudit.agent import orchestrate

    before = orchestrate.pass_key("screen", "inputs")
    assert before == orchestrate.pass_key("screen", "inputs")
    real = resources.files

    class Cfg:
        def __init__(self, base):
            self.base = base

        def joinpath(self, name):
            p = self.base.joinpath(name)

            class F:
                def is_file(self):
                    return p.is_file()

                def read_text(self, enc):
                    return p.read_text(enc) + "\n# changed cap"
            return F()

    monkeypatch.setattr(resources, "files",
                        lambda pkg: Cfg(real(pkg)) if pkg == "paperaudit.config" else real(pkg))
    assert orchestrate.pass_key("screen", "inputs") != before
