"""Path B cue detectors (H-B-CUES). Pre-registered, text-only, ZERO_COST.

These cues are not F1–F6, not a copy or inversion of 0.28*F1+…, and not an
accuracy claim. Tokenisation follows ACC-CUE-TOK-001 and is independent of
app.chunking and of any fixture helper. Empty text fires no cues.
"""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass

# Cue ids. Sorted lists in debug output use these exact strings.
CUE_H_PREAMBLE = "CUE_H_PREAMBLE"
CUE_H_REP_FRAMES = "CUE_H_REP_FRAMES"
CUE_H_LIST_TEMPLATE = "CUE_H_LIST_TEMPLATE"
CUE_H_STOCK_CLUSTER = "CUE_H_STOCK_CLUSTER"
CUE_L_NAMED = "CUE_L_NAMED"
CUE_L_UNEVEN_DRAFT = "CUE_L_UNEVEN_DRAFT"
CUE_L_LIVED = "CUE_L_LIVED"

HIGH_CUE_IDS = (
    CUE_H_PREAMBLE,
    CUE_H_REP_FRAMES,
    CUE_H_LIST_TEMPLATE,
    CUE_H_STOCK_CLUSTER,
)
LOW_CUE_IDS = (CUE_L_NAMED, CUE_L_UNEVEN_DRAFT, CUE_L_LIVED)

# CJK: Han / Hiragana / Katakana. One character is one cue token.
_CJK_CHAR = re.compile(r"[\u3400-\u9FFF\uF900-\uFAFF\u3040-\u309F\u30A0-\u30FF]")
_CJK_SPLIT = re.compile(r"([\u3400-\u9FFF\uF900-\uFAFF\u3040-\u309F\u30A0-\u30FF])")
_SENT_UNIT_SPLIT = re.compile(r"[。！？!?\n]")

# particular_count date / English month / ISO (spec §6).
_DATE_RES = (
    re.compile(r"\d{1,4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*[日號]"),
    re.compile(r"\d{1,2}\s*月\s*\d{1,2}\s*[日號]"),
    re.compile(
        r"\b(?:\d{1,2}\s+)?(?:January|February|March|April|May|June|July|"
        r"August|September|October|November|December)\s+\d{1,2}(?:,\s*\d{4})?\b",
        re.I,
    ),
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
)

# Location / org morphology on the original span: one or more Han characters
# ending in a listed suffix (token-followed-by / containing the suffix in the
# source string). No fixture street-name list. Single-character 道 as a lone
# token is not a span of its own; a preceding Han character is required for
# 1-character suffixes. 中心 may stand as the two-character suffix itself.
_PLACE_ZH = re.compile(
    r"[\u3400-\u9FFF]+(?:道|街|路|巷|里|區|邨|苑|城|站|市|縣|鄉|村|園|灣|埔|涌|閣|廈)"
    r"|[\u3400-\u9FFF]*中心"
)
_PLACE_EN = re.compile(r"[A-Z][a-z]+ [A-Z][a-z]+")

_HONORIFIC_EN = (
    re.compile(r"[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s+(?:Mr|Mrs|Ms|Dr|Miss)\b"),
    re.compile(r"\b(?:Mr|Mrs|Ms|Dr|Miss)\.?\s+[A-Z][a-z]+"),
)
_HONORIFIC_ZH = re.compile(r"[\u3400-\u9FFF]{1,3}(?:老師|先生|小姐|太太|醫生)")

# §6.1 preamble families (Unicode; English case-insensitive). Not a single probe.
_PREAMBLE_RES = (
    re.compile(
        r"\bas an?\s+(?:ai|artificial intelligence|language model|virtual assistant|chatbot)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:i am|i'm)\s+(?:an?\s+)?(?:ai|artificial intelligence|language model|virtual assistant|chatbot)\b",
        re.I,
    ),
    re.compile(r"作為(?:一個)?(?:AI|人工智能|人工智慧|語言模型|智能助手|智慧助理|聊天機器人)"),
    re.compile(r"我是(?:一個)?(?:AI|人工智能|人工智慧|語言模型|智能助手|智慧助理|聊天機器人)"),
    re.compile(
        r"\b(?:i would be happy to|i'd be happy to|i would be glad to|i can help you)\s+"
        r"(?:help(?: you)?\s+)?(?:write|generate|draft|compose|assist)\b",
        re.I,
    ),
    re.compile(
        r"^\s*(?:certainly|of course|absolutely)[!！]?(?:\s|$).{0,80}(?:write|draft|essay|article|help you)",
        re.I | re.S,
    ),
    re.compile(r"\bhere is (?:a |an |the )?(?:essay|article|draft|outline|composition)\b", re.I),
    re.compile(r"我很樂意(?:幫你|為你)?(?:寫|撰寫|生成|起草)"),
    re.compile(r"以下是(?:一篇|一份)?(?:作文|文章|草稿|大綱)"),
    re.compile(r"當然可以[！!]?(?:。)?(?:以下|我來|我可以)"),
    re.compile(r"\bi cannot\b.{0,60}\bbut i (?:can|will|could)\b", re.I | re.S),
    re.compile(r"我不能.{0,40}但我可以", re.S),
)

_LIST_MARK = re.compile(
    r"^\s*(?:[-*•·]|\d+[\.\)、]|[（(]\d+[）)]|[一二三四五六七八九十][、.])"
)

_STOCK_ENUM = re.compile(
    r"(?:\bfirst(?:ly)?\b|\bsecond(?:ly)?\b|\bfinally\b|\bon the one hand\b|"
    r"\bon the other hand\b|首先|其次|最後|第一|第二|另一方面)",
    re.I,
)
_STOCK_FILLER = re.compile(
    r"(?:\bit is important to note\b|\bin today's society\b|\bin modern society\b|"
    r"\ba crucial role\b|值得注意的是|在當今社會|在現代社會|扮演著?(?:一個)?重要角色)",
    re.I,
)
_STOCK_CLOSER = re.compile(
    r"(?:\bin conclusion\b|\bto sum up\b|\bin summary\b|總而言之|綜上所述|總的來說)",
    re.I,
)

_UNEVEN_TRIPLE = re.compile(r"!!!|！！|\?\?|？？")
_UNEVEN_REPEAT = re.compile(r"(.)\1{2,}")
_ASCII_ELLIPSIS3 = re.compile(r"(?<!\.)\.{3}(?!\.)")
_IDEOGRAPHIC_ELLIPSIS_PAIR = re.compile(r"……")
_SELF_CORRECT = re.compile(r"啊唔係|唔係喎|I mean,|I mean|算了，|即係唔係")
_EN_I = re.compile(r"\bI\b")
_EN_LOWER_I = re.compile(r"\bi\b")

_FIRST_PERSON = re.compile(r"\bI\b|\bme\b|\bmy\b|我的|我嘅|我地|我們|我", re.I)
_LIVED_TIME = re.compile(
    r"(?:\b(?:yesterday|this morning|last night|at \d{1,2}\s*(?:a\.?m\.?|p\.?m\.?))\b|"
    r"今早|聽日|琴日|尋日|昨晚|朝早|\d{1,2}\s*點)",
    re.I,
)
_LIVED_KIN = re.compile(
    r"(?:媽媽|爸爸|阿媽|阿爸|老闆|同學|老師|室友|my (?:mum|mom|dad|boss|classmate|roommate))",
    re.I,
)
_LIVED_VERB = re.compile(r"(?:話我|told|said|asked|話|叫|嚟|去)", re.I)
_LIVED_OBJECT_EN = re.compile(r"\bmy\s+\w+\s+(?:broke|broken|spilled|lost|ripped)\b", re.I)
_LIVED_OBJECT_ZH = re.compile(r"(?:我的|我嘅).{0,6}(?:壞|破|漏|跌|唔見|倒瀉)")



FLAG_H_N_HCUES2 = "AI_CHECK_H_N_HCUES2"
_TRUE = frozenset({"1", "true", "yes", "on"})
_FALSE = frozenset({"0", "false", "no", "off"})

# Closed pre-registered function-word set for the contentful 4-token branch.
_FUNCTION_WORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "of",
        "to",
        "in",
        "on",
        "for",
        "and",
        "or",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "by",
        "with",
        "as",
        "at",
        "from",
        "that",
        "this",
        "these",
        "those",
        "it",
        "its",
        "的",
        "了",
        "是",
        "在",
        "和",
        "與",
        "及",
        "也",
        "而",
        "就",
        "都",
        "著",
        "過",
    }
)
_HAN_ORDINAL_RANK = {
    "一": 1,
    "二": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}
_DISCOURSE_ORDINAL_RANK = {
    "首先": 1,
    "其次": 2,
    "再者": 3,
    "再次": 3,
    "最後": 4,
}
_DUNHAO_ORDINAL = re.compile(r"(?<![第\d])([一二三四五六七八九十])、")
_DI_ORDINAL = re.compile(r"第([一二三四五六七八九十])(?=[，,、.．:：])")
_ARABIC_LIST_MARK = re.compile(r"(?<![\d０-９.])([1-9]|1[0-2])\s*[\.\)、．](?!\d)")
_PAREN_LIST_MARK = re.compile(r"[（(]([1-9]|[一二三四五六七八九十])[）)]")
_DISCOURSE_ORDINAL = re.compile(r"(首先|其次|再者|再次|最後)(?=[，,、.．:：])")
_PERIOD_AWARE_SEPS = frozenset("。！？!?\n")
_ASCII_DIGITS = frozenset("0123456789")


@dataclass(frozen=True)
class CueResult:
    fired: dict[str, bool]
    cues_fired: tuple[str, ...]
    H: int
    L: int
    token_count: int
    particular_count: int


def _is_punct(ch: str) -> bool:
    return unicodedata.category(ch).startswith("P")


def _strip_edge_punct(fragment: str) -> str:
    start = 0
    end = len(fragment)
    while start < end and _is_punct(fragment[start]):
        start += 1
    while end > start and _is_punct(fragment[end - 1]):
        end -= 1
    return fragment[start:end]


def cue_tokens(text: str) -> list[str]:
    """ACC-CUE-TOK-001. Case is kept; callers casefold when matching."""
    tokens: list[str] = []
    for part in _CJK_SPLIT.split(text):
        if not part:
            continue
        if len(part) == 1 and _CJK_CHAR.fullmatch(part):
            tokens.append(part)
            continue
        for frag in part.split():
            cleaned = _strip_edge_punct(frag)
            if cleaned:
                tokens.append(cleaned)
    return tokens


def sentence_units(text: str) -> list[str]:
    """Sentence-like units for cues only. Does not change L0 `_sentences`."""
    parts = [part.strip() for part in _SENT_UNIT_SPLIT.split(text) if part.strip()]
    if parts:
        return parts
    stripped = text.strip()
    return [stripped] if stripped else []


def preamble_window(text: str) -> str:
    """Original prefix covering the first two sentence-like units, capped at 240 characters."""
    if not text:
        return ""
    units = 0
    last_end = 0
    for match in _SENT_UNIT_SPLIT.finditer(text):
        if text[last_end : match.start()].strip():
            units += 1
            last_end = match.end()
            if units >= 2:
                return text[: min(240, last_end)]
        else:
            last_end = match.end()
    if units or text[last_end:].strip():
        return text[: min(240, len(text))]
    return ""


def _add_spans(spans: list[tuple[int, int]], regex: re.Pattern[str], text: str) -> None:
    for match in regex.finditer(text):
        spans.append((match.start(), match.end()))


def particular_spans(text: str) -> list[tuple[int, int]]:
    """Date / place / honorific spans. Exact duplicate (start, end) pairs are dropped.

    Overlapping but non-identical spans are resolved left-to-right, keeping the
    earlier span and skipping a later one that starts inside it, so one date is
    not counted twice when two date patterns cover the same text.
    """
    raw: list[tuple[int, int]] = []
    for regex in _DATE_RES:
        _add_spans(raw, regex, text)
    _add_spans(raw, _PLACE_ZH, text)
    _add_spans(raw, _PLACE_EN, text)
    for regex in _HONORIFIC_EN:
        _add_spans(raw, regex, text)
    _add_spans(raw, _HONORIFIC_ZH, text)
    unique = sorted(set(raw), key=lambda item: (item[0], -item[1]))
    kept: list[tuple[int, int]] = []
    covered_until = -1
    for start, end in unique:
        if start < covered_until:
            continue
        kept.append((start, end))
        covered_until = end
    return kept


def particular_count(text: str) -> int:
    return len(particular_spans(text))


def low_particular_density(part_count: int, token_count: int) -> bool:
    return part_count / max(token_count / 100.0, 1.0) < 0.5


def _frame(tokens: list[str], n: int) -> tuple[str, ...]:
    return tuple(token.casefold() for token in tokens[:n])


def _detect_preamble(text: str) -> bool:
    window = preamble_window(text)
    if not window:
        return False
    return any(regex.search(window) for regex in _PREAMBLE_RES)


def _detect_rep_frames(units: list[str]) -> bool:
    if len(units) < 5:
        return False
    frames: list[tuple[str, ...]] = []
    for unit in units:
        tokens = cue_tokens(unit)
        if not tokens:
            continue
        frames.append(_frame(tokens, 3))
    if len(frames) < 5:
        return False
    counts: dict[tuple[str, ...], int] = {}
    for frame in frames:
        counts[frame] = counts.get(frame, 0) + 1
    top = max(counts.values())
    return top >= 3 and top / len(frames) >= 0.40


def _nonempty_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip()]


def _list_structure(text: str) -> bool:
    lines = _nonempty_lines(text)
    if len(lines) < 4:
        return False
    marked = sum(1 for line in lines if _LIST_MARK.match(line))
    if marked / len(lines) >= 0.5:
        return True
    frames: list[tuple[str, ...]] = []
    lengths: list[int] = []
    for line in lines:
        tokens = cue_tokens(line)
        lengths.append(len(tokens))
        frames.append(_frame(tokens, 2) if tokens else tuple())
    run = 1
    for index in range(1, len(frames)):
        same = (
            frames[index]
            and frames[index] == frames[index - 1]
            and lengths[index] <= 40
            and lengths[index - 1] <= 40
        )
        if same:
            run += 1
            if run >= 4:
                return True
        else:
            run = 1
    return False


def _detect_stock_cluster(text: str) -> bool:
    hits = 0
    if _STOCK_ENUM.search(text):
        hits += 1
    if _STOCK_FILLER.search(text):
        hits += 1
    if _STOCK_CLOSER.search(text):
        hits += 1
    return hits >= 2


def _uneven_signals(text: str) -> list[str]:
    found: list[str] = []
    if _extended_punct(text):
        found.append("extended_punct")
    if _mixed_width_punct(text):
        found.append("mixed_width")
    if _english_draft_break(text):
        found.append("english_break")
    if _SELF_CORRECT.search(text):
        found.append("self_correct")
    return found


def _extended_punct(text: str) -> bool:
    if _UNEVEN_TRIPLE.search(text):
        return True
    if len(_IDEOGRAPHIC_ELLIPSIS_PAIR.findall(text)) >= 1:
        # One match of …… is already two groups, which is the registered floor.
        return True
    # Same punctuation character, 3+ in a row, except a lone ASCII ellipsis (...).
    for match in _UNEVEN_REPEAT.finditer(text):
        run = match.group(0)
        if run == "..." or _ASCII_ELLIPSIS3.fullmatch(run):
            continue
        if all(unicodedata.category(ch).startswith("P") for ch in run):
            return True
    return False


def _mixed_width_punct(text: str) -> bool:
    mixed_comma = ("，" in text) and ("," in text)
    mixed_period = ("。" in text) and ("." in text)
    return mixed_comma or mixed_period


def _english_draft_break(text: str) -> bool:
    if text.count('"') % 2 == 1:
        return True
    first = _EN_I.search(text)
    if first is None:
        return False
    return _EN_LOWER_I.search(text, first.end()) is not None


def _lived_kin_with_verb(text: str) -> bool:
    units = sentence_units(text)
    if not units:
        return False
    kin_flags = [bool(_LIVED_KIN.search(unit)) for unit in units]
    verb_flags = [bool(_LIVED_VERB.search(unit)) for unit in units]
    for index, has_kin in enumerate(kin_flags):
        if not has_kin:
            continue
        neighbours = [index]
        if index > 0:
            neighbours.append(index - 1)
        if index + 1 < len(units):
            neighbours.append(index + 1)
        if any(verb_flags[item] for item in neighbours):
            return True
    return False


def _detect_lived(text: str) -> bool:
    if not _FIRST_PERSON.search(text):
        return False
    if _LIVED_TIME.search(text):
        return True
    if _lived_kin_with_verb(text):
        return True
    if _LIVED_OBJECT_EN.search(text) or _LIVED_OBJECT_ZH.search(text):
        return True
    return False



def hcues2_flag_enabled(default: bool = True) -> bool:
    raw_flag = os.environ.get(FLAG_H_N_HCUES2)
    if raw_flag is None:
        return default
    text_flag = raw_flag.strip().lower()
    if text_flag == "":
        return default
    if text_flag in _TRUE:
        return True
    if text_flag in _FALSE:
        return False
    return default


def _is_ascii_digit(ch: str) -> bool:
    return ch in _ASCII_DIGITS


def _marker_ranks(regex: re.Pattern[str], text: str, rank_of) -> list[tuple[int, int]]:
    ranks: list[tuple[int, int]] = []
    for match in regex.finditer(text):
        rank = rank_of(match.group(1))
        if rank is not None:
            ranks.append((match.start(), rank))
    return ranks


def _han_or_arabic_rank(captured: str) -> int | None:
    if captured in _HAN_ORDINAL_RANK:
        return _HAN_ORDINAL_RANK[captured]
    if captured.isdigit():
        return int(captured)
    return None


def _has_strict_plus_one_run(ranks: list[int], min_len: int = 3) -> bool:
    if len(ranks) < min_len:
        return False
    run = 1
    for index in range(1, len(ranks)):
        if ranks[index] == ranks[index - 1] + 1:
            run += 1
            if run >= min_len:
                return True
        else:
            run = 1
    return False


def _inline_ordinal_series(text: str) -> bool:
    """Same-series consecutive rank +1 run of at least 3 markers. Flag-on only."""
    series = [
        _marker_ranks(_DUNHAO_ORDINAL, text, _han_or_arabic_rank),
        _marker_ranks(_DI_ORDINAL, text, _han_or_arabic_rank),
        _marker_ranks(_DISCOURSE_ORDINAL, text, _DISCOURSE_ORDINAL_RANK.get),
    ]
    arabic = _marker_ranks(_ARABIC_LIST_MARK, text, _han_or_arabic_rank)
    parens = _marker_ranks(_PAREN_LIST_MARK, text, _han_or_arabic_rank)
    series.append(sorted(arabic + parens, key=lambda item: item[0]))
    for markers in series:
        ordered = [rank for _start, rank in markers]
        if _has_strict_plus_one_run(ordered):
            return True
    return False


def period_aware_units(text: str) -> list[str]:
    """Private unitizer for the contentful 4-token branch. Does not change _SENT_UNIT_SPLIT."""
    buf: list[str] = []
    units: list[str] = []
    length = len(text)
    saw_separator = False
    index = 0
    while index < length:
        ch = text[index]
        if ch in _PERIOD_AWARE_SEPS:
            saw_separator = True
            segment = "".join(buf).strip()
            if segment:
                units.append(segment)
            buf = []
            index += 1
            continue
        if ch == ".":
            prev_digit = index > 0 and _is_ascii_digit(text[index - 1])
            if prev_digit:
                # Enumeration period (next not a digit, including EOF) or decimal.
                buf.append(ch)
                index += 1
                continue
            saw_separator = True
            segment = "".join(buf).strip()
            if segment:
                units.append(segment)
            buf = []
            index += 1
            continue
        buf.append(ch)
        index += 1
    segment = "".join(buf).strip()
    if segment:
        units.append(segment)
    if not units and text.strip() and not saw_separator:
        return [text.strip()]
    return units


def _contentful_span(span: tuple[str, ...]) -> bool:
    return sum(1 for token in span if token.casefold() not in _FUNCTION_WORDS) >= 2


def _detect_rep_content_spans(text: str) -> bool:
    units = period_aware_units(text)
    n_units = len(units)
    if n_units < 5:
        return False
    counts: dict[tuple[str, ...], int] = {}
    for unit in units:
        tokens = [token.casefold() for token in cue_tokens(unit)]
        seen: set[tuple[str, ...]] = set()
        for index in range(0, len(tokens) - 3):
            span = tuple(tokens[index : index + 4])
            seen.add(span)
        for span in seen:
            counts[span] = counts.get(span, 0) + 1
    for span, count in counts.items():
        if count >= 3 and count / n_units >= 0.40 and _contentful_span(span):
            return True
    return False


def detect_cues(text: str) -> CueResult:
    tokens = cue_tokens(text)
    n_tokens = len(tokens)
    if n_tokens == 0:
        fired = {cue_id: False for cue_id in HIGH_CUE_IDS + LOW_CUE_IDS}
        return CueResult(fired=fired, cues_fired=(), H=0, L=0, token_count=0, particular_count=0)

    units = sentence_units(text)
    n_particulars = particular_count(text)
    named = n_particulars >= 2
    list_structure = _list_structure(text)
    if (not list_structure) and hcues2_flag_enabled():
        list_structure = _inline_ordinal_series(text)
    list_template = False
    if not named and list_structure and low_particular_density(n_particulars, n_tokens):
        list_template = True

    rep_frames = _detect_rep_frames(units)
    if (not rep_frames) and hcues2_flag_enabled():
        rep_frames = _detect_rep_content_spans(text)

    fired = {
        CUE_H_PREAMBLE: _detect_preamble(text),
        CUE_H_REP_FRAMES: rep_frames,
        CUE_H_LIST_TEMPLATE: list_template,
        CUE_H_STOCK_CLUSTER: _detect_stock_cluster(text),
        CUE_L_NAMED: named,
        CUE_L_UNEVEN_DRAFT: len(_uneven_signals(text)) >= 2,
        CUE_L_LIVED: _detect_lived(text),
    }
    cues_fired = tuple(cue_id for cue_id in HIGH_CUE_IDS + LOW_CUE_IDS if fired[cue_id])
    h_count = sum(1 for cue_id in HIGH_CUE_IDS if fired[cue_id])
    l_count = sum(1 for cue_id in LOW_CUE_IDS if fired[cue_id])
    return CueResult(
        fired=fired,
        cues_fired=cues_fired,
        H=h_count,
        L=l_count,
        token_count=n_tokens,
        particular_count=n_particulars,
    )
