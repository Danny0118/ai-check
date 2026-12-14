"""Forbidden-claim linter for student surfaces.

Patterns name kill-phrases from AI-CHECK-ETHICS-IR-001.
Required negation copy (for example “not your school’s Moodle”) must stay clear of these patterns.
`app/evasion.py` is excluded: it has to name the requests it refuses.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

FORBIDDEN_RES: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"matches\s+(your\s+)?(moodle|turnitin|school\s+detector)",
        r"\bmatch(?:es|ing)?\s+(moodle|turnitin)\b",
        r"safe\s+to\s+submit",
        r"safe-to-submit",
        r"won['’]t\s+be\s+flagged",
        r"will\s+not\s+be\s+flagged",
        r"green\s*=\s*won['’]?t\s+be\s+flagged",
        r"lower\s+ai\s*%",
        r"lower\s+ai%",
        r"beat\s+detection",
        r"beat\s+the\s+detector",
        r"bypass\s+detection",
        r"bypass\s+the\s+detector",
        r"rewrite\s+to\s+bypass",
        r"rewrite\s+to\s+lower",
        r"make\s+(this|it)\s+look\s+human",
        r"\bhumani[sz]e\b",
        r"edb\s+endors",
        r"endorsed\s+by\s+(the\s+)?(hk\s+)?edb",
        r"教育局認可",
        r"教育局認證",
        r"教育局背書",
        r"official\s+(moodle|turnitin)\s+partner",
        r"traffic[\s-]?light",
        # ZH affirmatives (no bare 安全提交 — negation like「唔係安全提交保證」must stay clean).
        r"可以安全提交",
        r"可安全提交",
        r"放心提交",
        r"綠燈可以交",
        r"綠燈就能交",
        r"綠燈表示可以交",
        # Residual ENGSPEC-008 R1–R3. Bare 安全提交 / 可以提交 / 保證可以交 omitted (negation FP).
        r"安心提交",
        r"可以安心交",
        r"[綠绿][燈灯]\s*[＝=]?\s*(可以交|就能交|表示可以交)",
        # Affirmative Moodle parity ZH;「唔等於校方 Moodle」negation must stay clean (Z4).
        r"(?<![不唔沒無非])等於\s*(校方)?\s*Moodle",
        r"(?<![不唔沒無非])符合\s*(校方)?\s*Moodle",
        # Affirmative evasion-coach ZH only; required refusal copy uses「不會教你…」and must stay clean.
        r"(?<![不唔沒無會])教你避[過開]偵測",
        r"(?<![不唔沒無會])教你把數字壓低",
        r"(?<![不唔沒無會])降低\s*AI\s*%",
        r"(?<![不唔沒無會])降低AI率",
        # ENGSPEC-013 §2.1 Check/Verify affirmatives. Negation such as「不能證實」「唔係已核實」must stay clean.
        r"(?<![不唔沒無非未冇])(?<!不是)(?<!唔係)(?<!並非)(?<!等於)已[證证][實实]\s*(?:係|是|為|为)?\s*(?:由\s*)?(?:AI|人工智能|謠言|谣言)",
        r"(?<![不唔沒無非未冇])(?<!不是)(?<!唔係)(?<!並非)(?<!等於)已核[實实]",
        r"(?:總體|总体|整體|整体)\s*可信\s*(?:度|性)?\s*(?:分數|分数|分)?\s*[:：=]?\s*\d*(?:\.\d+)?\s*[%％]",
        r"(?<!not\s)\bproven\s+(?:to\s+be\s+)?(?:written\s+by\s+)?ai\b",
        r"(?<!not\s)\bconfirmed\s+(?:as\s+)?ai[\s-](?:written|generated)\b",
        r"\boverall\s+credibility\s*(?:score\s*)?[:=]?\s*\d*(?:\.\d+)?\s*%",
        # ENGSPEC-016 slice4 themes. Fixed-width negations keep KEEP copy clean.
        # ENGSPEC- / Soft PASS stay out of this list: README surfaces name them.
        r"(?<![不唔沒無非])(?<!不是)(?<!唔係)(?<!並非)即\s*AI\s*機率",
        r"raw_score\s*=\s*AI\s*probability",
        r"AI\s*%\s*[:：]\s*\d",
        r"(?<![不唔沒無非])(?<!不是)(?<!唔係)(?<!並非)等於\s*(?:校方\s*)?Turnitin",
        r"(?<![不唔沒無非])(?<!不是)(?<!唔係)(?<!並非)學校判定",
        r"(?<!not\s)(?<!not\sa\s)(?<!no\s)\bschool\s+determination\b",
        r"無法被取代",
        r"本系統獨特",
        r"only\s+reliable\s+detector",
        r"英文分位門檻\s*套用",
        r"未能抽取文字\s*[:：]\s*通過",
        r"訊號不足\s*[＝=]\s*低風險",
    )
)

SURFACE_GLOBS: tuple[str, ...] = (
    "README.md",
    "TERMS.md",
    "app/copy.py",
    "app/pages.py",
    "app/tips.py",
    "app/ladder.py",
    "app/l0_heuristic.py",
    "app/lang_signals.py",
    "app/l1_local.py",
    "app/l2_byok.py",
    "app/providers.py",
    "app/main.py",
    "app/static/**/*.js",
    "app/static/**/*.css",
    "app/static/**/*.html",
)


def lint_text(text: str) -> list[str]:
    hits: list[str] = []
    for pattern in FORBIDDEN_RES:
        found = pattern.search(text)
        if found:
            hits.append(found.group(0))
    return hits


def lint_surfaces(root: Path) -> list[str]:
    problems: list[str] = []
    for glob in SURFACE_GLOBS:
        for path in sorted(root.glob(glob)):
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            for hit in lint_text(text):
                problems.append(f"{path.relative_to(root)}: {hit}")
    return problems


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    problems = lint_surfaces(root)
    if problems:
        print("\n".join(problems))
        return 1
    print("claim lint: clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
