"""Rubric-gated homework tips.

Kinds: homework_process | homework_structure | rubric_alignment.
targets_detector_score is always false. No rewrite and no detector coaching.

Tips quote a real task line from the requirements. Letterheads and bare titles
are skipped so the advice is about the work, not the institution name.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.claim_lint import lint_text
from app.i18n import normalize_lang, tip_line
from app.rubric import normalize_requirements, requirements_ok

ALLOWED_KINDS = frozenset({"homework_process", "homework_structure", "rubric_alignment"})

_SECTION_WORDS = (
    "introduction",
    "method",
    "methodology",
    "results",
    "discussion",
    "conclusion",
    "references",
    "abstract",
    "引言",
    "方法",
    "結果",
    "讨论",
    "討論",
    "結論",
    "结论",
    "參考文獻",
    "参考文献",
    "摘要",
)
_TASK_RE = re.compile(
    r"\b(include|explain|describe|discuss|compare|evaluate|analyse|analyze|submit|write|provide|identify|justify|reflect|show|outline|list)\b"
    r"|必須|需要|請|說明|描述|比較|提交|撰寫|包括|字|解释|说明|提交|包括",
    re.IGNORECASE,
)
_MARK_RE = re.compile(r"\b(marks|mark|criterion|criteria|rubric)\b|評分|分數|评分|分数", re.IGNORECASE)


@dataclass(frozen=True)
class Tip:
    kind: str
    text_zh: str
    text_en: str
    text: str
    targets_detector_score: bool = False

    def __post_init__(self) -> None:
        if self.kind not in ALLOWED_KINDS:
            raise ValueError(f"unknown tip kind: {self.kind}")
        if self.targets_detector_score:
            raise ValueError("tips must not target a detector score")
        hits = lint_text(self.text_zh) + lint_text(self.text_en) + lint_text(self.text)
        if hits:
            raise ValueError(f"tip failed claim lint: {hits}")

    def as_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "text": self.text,
            "text_zh": self.text_zh,
            "text_en": self.text_en,
            "targets_detector_score": False,
        }


def _snippet(text: str, limit: int = 110) -> str:
    flat = re.sub(r"\s+", " ", text).strip()
    if len(flat) <= limit:
        clipped = flat
    else:
        clipped = flat[: limit - 1].rstrip() + "…"
    if lint_text(clipped):
        return "[rules]"
    return clipped


def _letterhead(line: str) -> bool:
    letters = [ch for ch in line if ch.isalpha()]
    if len(letters) < 8:
        return False
    upper = sum(1 for ch in letters if ch.isupper())
    return upper / len(letters) > 0.65


def _task_lines(requirements: str) -> list[str]:
    found: list[str] = []
    for raw in requirements.splitlines():
        line = raw.strip(" -\t#*>")
        if not (24 <= len(line) <= 180) or _letterhead(line):
            continue
        if "@" in line or "http://" in line.lower() or "https://" in line.lower():
            continue
        if not (_TASK_RE.search(line) or _MARK_RE.search(line)):
            continue
        snippet = _snippet(line, 110)
        if snippet not in found:
            found.append(snippet)
    return found[:4]


def _sections(requirements: str) -> list[str]:
    found: list[str] = []
    lowered = requirements.lower()
    for word in _SECTION_WORDS:
        if word.lower() in lowered and word not in found:
            found.append(word)
    return found


def _essay_mentions(essay: str, section: str) -> bool:
    return section.lower() in essay.lower()


def _render(lang: str, key: str, **values: str) -> str:
    return tip_line(lang, key, **values)


def build_tips(requirements: str, essay: str, lang: str | None = None) -> list[Tip]:
    if not requirements_ok(requirements):
        return []
    rules = normalize_requirements(requirements)
    tasks = _task_lines(rules)
    sections = _sections(rules)
    missing = [section for section in sections if not _essay_mentions(essay, section)]
    present = next((section for section in sections if _essay_mentions(essay, section)), "")
    task = tasks[0] if tasks else ""
    criterion = tasks[1] if len(tasks) > 1 else task
    section_text = "、".join(sections)

    def pack(code: str) -> tuple[str, str, str]:
        if task:
            process = _render(code, "tip_process", task=task)
        else:
            process = _render(code, "tip_vague")
        if missing:
            structure = _render(code, "tip_missing", sections=section_text or missing[0], missing=missing[0])
        elif present:
            structure = _render(code, "tip_present", section=present)
        else:
            structure = _render(code, "tip_vague")
        if criterion:
            alignment = _render(code, "tip_align", criterion=criterion)
        else:
            alignment = _render(code, "tip_vague")
        return process, structure, alignment

    zh_process, zh_structure, zh_align = pack("zh-Hant")
    en_process, en_structure, en_align = pack("en")
    show = normalize_lang(lang)
    shown_process, shown_structure, shown_align = pack(show)
    return [
        Tip("homework_process", zh_process, en_process, shown_process),
        Tip("homework_structure", zh_structure, en_structure, shown_structure),
        Tip("rubric_alignment", zh_align, en_align, shown_align),
    ]
