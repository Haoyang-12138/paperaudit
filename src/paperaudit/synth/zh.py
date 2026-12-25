"""SYN-03: a Chinese version of REPORT.md (REPORT.zh.md).

Headings, field labels and the fixed sentences of the report are translated from a phrase
table; what a finding says (observations, quotes, locators, detector ids) is left as written,
because it is the evidence and must match the paper and the English report word for word.
"""

from __future__ import annotations

import re
from pathlib import Path

PHRASES: list[tuple[str, str]] = [
    ("# paper-audit report — ", "# paper-audit 报告 — "),
    (("> Findings are **candidates produced by deterministic checks**, not verdicts. Each one "
     "lists what was checked, what benign explanations were tried and what is still needed. "
     "An extraction error is always a possible cause: compare with the evidence crop."),
     ("> 这里的发现是**确定性检查产生的候选问题**，不是结论。每一条都写明检查了什么、尝试过哪些"
     "无害解释、还缺什么。抽取错误始终是可能原因之一：请对照证据截图。")),
    ("## Summary", "## 概要"),
    ("## Coverage", "## 检查覆盖"),
    ("## Claims (LLM proposal, quotes verified)", "## 论文主张（LLM 提出，引文已核对）"),
    ("## Open findings", "## 待查发现"),
    ("## Direction by root cause", "## 按根因的方向"),
    ("## Intent", "## 意图"),
    ("## Explained or informational", "## 已解释或仅供参考"),
    ("## Extraction notes", "## 抽取说明"),
    ("## Unverified DOIs", "## 未核实的 DOI"),
    ("| detector | result | tested | candidates | scope / reason |",
     "| 检测器 | 结果 | 已测 | 候选 | 范围 / 原因 |"),
    ("- open findings: ", "- 待查发现："),
    ("- explained / informational: ", "- 已解释 / 仅供参考："),
    ("- direction tags on open findings: ", "- 待查发现的方向标签："),
    ("None at the tested scope.", "在已测范围内没有。"),
    ("- **Where:**", "- **位置：**"),
    ("- **Observed:**", "- **观察：**"),
    ("- **Expected:**", "- **预期：**"),
    ("- **Status:**", "- **状态：**"),
    ("**intent tags:**", "**意图标签：**"),
    ("**direction:**", "**方向：**"),
    ("- **Benign explanations tried:**", "- **已尝试的无害解释：**"),
    ("- **Still needed:**", "- **仍需：**"),
    ("- **Bears on claim", "- **涉及主张"),
    ("- **Refuter", "- **反驳者"),
    ("- **Human decision:**", "- **人工判断：**"),
    ("favours the authors", "有利于作者"),
    ("against the authors", "不利于作者"),
    ("no benign explanation found", "未找到无害解释"),
    (("Not decided by this tool. Read the direction counts with the provenance (P), recurrence "
     "across papers (R, `paperaudit set run`) and whether benign explanations are exhausted (E)."),
     ("本工具不判断意图。请结合出处（P）、跨论文复现（R，`paperaudit set run`）以及无害解释是否"
     "已排除（E）来看方向统计。")),
    (("Not run in a single-paper run: publication status, cross-document fingerprints (use case "
     "run / set run), panel-level image crops."),
     "单篇运行不包括：出版状态、跨文档指纹（请用 case run / set run）、面板级图片裁剪。"),
]
WORDS = [(r"\bcandidate\b", "候选"), (r"\bnot_run\b", "未运行"),
         (r"\bpass_at_tested_scope\b", "已测范围内通过"),
         (r"\binsufficient_evidence\b", "证据不足"), (r"\bexplained_benign\b", "已解释为无害")]


def translate(md: str) -> str:
    out = md
    for en, zh in PHRASES:
        out = out.replace(en, zh)
    # status words only inside the coverage table rows, where they are labels
    lines = []
    for line in out.split("\n"):
        if line.startswith("| `"):
            for pat, zh in WORDS:
                line = re.sub(pat, zh, line)
        lines.append(line)
    return "\n".join(lines)


def write_zh(report: Path) -> Path:
    zh = report.with_name("REPORT.zh.md")
    zh.write_text(translate(report.read_text("utf-8")), "utf-8")
    return zh
