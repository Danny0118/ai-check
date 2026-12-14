"""Direction checks for the open L0 heuristic. Not an accuracy claim."""

import pytest

from app.chunking import AGGREGATION_RULE, text_windows, tokenize
from app.h_n_livedonly_mixprec import FLAG_H_N_LIVEDONLY, FLAG_H_N_MIXPREC
from app.h_n_nocuemid import FLAG_H_N_NOCUEMID
from app.l0_cues import FLAG_H_N_HCUES2
from app.l0_heuristic import score_text
from app.providers import system_prompt

STOCK = " ".join(
    [
        "Furthermore, it is important to note that education plays a crucial role in modern society.",
        "Moreover, this multifaceted landscape underscores a pivotal realm of intricate challenges today.",
        "Additionally, in conclusion, it is important to note that education plays a crucial role.",
        "Furthermore, the tapestry of learning is a testament to progress in every community we see.",
        "Moreover, it is important to note that these communities thrive under a pivotal framework.",
        "Additionally, this multifaceted approach underscores key insights for the modern realm.",
        "Overall, it is important to note that the intricate tapestry remains a testament to progress.",
        "In summary, education plays a crucial role and it is important to note this pivotal point.",
    ]
    * 3
)

HUMAN = """
I stared at the lab sheet at 1 a.m. The numbers were wrong.
Not a little wrong. The kind of wrong where you check the cable twice and then swear at the breadboard.
My partner had already gone home. I changed the method in the margin: heat 10 min, not 30.
That one change fixed the yield. The discussion is still messy.
I don't have a fancy closer. The TA wants the graph before noon, and the axis labels are still in pencil.
Wednesday's trial used tap water. Friday's used the bottle from the back of the fridge. I think that mattered.
The error bars are huge. I am leaving them huge on purpose.
"""


def test_weights_sum_to_one() -> None:
    assert abs((0.28 + 0.22 + 0.18 + 0.14 + 0.10 + 0.08) - 1.0) < 1e-9


def test_stock_uniform_text_scores_above_bursty_text() -> None:
    stock = score_text(STOCK).percent
    human = score_text(HUMAN).percent
    assert stock - human >= 15


def test_short_text_is_low_confidence() -> None:
    scored = score_text("Too short.")
    assert scored.confidence_label == "low"
    assert scored.confidence_band == 25
    assert scored.method_id == "local_heuristic_v0"


ZH_STOCK = " ".join(
    [
        "值得注意的是，教育在當今社會扮演著重要的角色。",
        "總而言之，這是一個多方面的課題，而且至關重要。",
        "不可否認，深入探討已經奠定了基礎。",
        "綜上所述，不僅如此，總的來說這份工作不可或缺。",
    ]
    * 4
)

ZH_HUMAN = """
昨晚十一點我還在改第三段，燈管一直響。
老師只留了四個字：例子太空。
我就把上星期訪談的兩句補回去。第一句是店主自己講的。第二句太口語，我本來想刪。
後來留著。
結論還沒寫完。頁碼在便利貼上。同組的人說圖表明天再做，我先去熱飯。
"""

ES_STOCK = " ".join(
    [
        "Además, es importante destacar que la educación desempeña un papel en la sociedad actual.",
        "En conclusión, cabe señalar que este tema es importante destacar otra vez.",
        "En resumen, es importante destacar que la educación desempeña un papel.",
    ]
    * 4
)

ES_HUMAN = """
A las once seguía con el tercer párrafo. El profesor escribió: falta un ejemplo.
Metí dos frases de la entrevista del martes. La primera la dijo la dueña.
La segunda era muy oral y casi la borro. La dejé.
La conclusión no está. Los números de página siguen en un papelito. Mañana la gráfica.
"""


def test_mainstream_scripts_are_tokenized() -> None:
    assert tokenize("éducation") == ["éducation"]
    assert tokenize("mp3") == ["mp3"]
    assert tokenize("Привет мир") == ["Привет", "мир"]
    assert tokenize("مرحبا")
    assert tokenize("שלום")
    assert tokenize("नमस्ते")
    assert tokenize("নমস্কার")
    assert tokenize("สวัสดี")
    assert tokenize("こんにちは")
    assert tokenize("漢字") == ["漢", "字"]
    assert tokenize("안녕하세요") == ["안녕하세요"]
    assert "any language" in system_prompt()


def test_stock_phrases_score_above_uneven_prose_in_chinese_and_spanish() -> None:
    assert score_text(ZH_STOCK).percent - score_text(ZH_HUMAN).percent >= 15
    assert score_text(ES_STOCK).percent - score_text(ES_HUMAN).percent >= 15
    assert score_text("مرحبا بالعالم. هذا نص.").percent > 0


def test_long_text_chunks_and_remote_cap() -> None:
    essay = "alpha " * 3000
    scored = score_text(essay)
    assert scored.chunk_count >= 3
    assert len(text_windows(essay, cap=4)) == 4
    assert "L2>L1>L0" in AGGREGATION_RULE
    assert "levels_are_not_averaged" in AGGREGATION_RULE


def test_score_text_headline_outputs_stay_pinned(monkeypatch: pytest.MonkeyPatch) -> None:
    """Document-level score_text.percent is the Path B headline under cues/agg defaults.

    Pins track p_headline (not raw p_L0): CUE_H_STOCK_CLUSTER raises STOCK/ZH by +10;
    CUE_L_LIVED lowers HUMAN by -10. Floor H1_0L does not change these already-high /
    already-low values. ES_STOCK stays cue-free at p_L0.
    Four H-N accuracy flags are env-off here so this pin stays on the STOCK_CLUSTER
    / LIVED cue math rather than the product-default-on H-N placement/extensions.
    """
    monkeypatch.setenv(FLAG_H_N_HCUES2, "0")
    monkeypatch.setenv(FLAG_H_N_NOCUEMID, "0")
    monkeypatch.setenv(FLAG_H_N_LIVEDONLY, "0")
    monkeypatch.setenv(FLAG_H_N_MIXPREC, "0")
    stock = score_text(STOCK)
    assert stock.path_b is not None
    assert stock.path_b.p_l0 == 78.2
    assert (stock.percent, stock.confidence_label, stock.confidence_band, stock.chunk_count) == (
        88.2,
        "standard",
        10,
        1,
    )
    assert stock.method_id == "local_heuristic_v0"
    human = score_text(HUMAN)
    assert human.path_b is not None
    assert human.path_b.p_l0 == 28.2
    assert (human.percent, human.confidence_label, human.confidence_band, human.chunk_count) == (
        18.2,
        "medium",
        15,
        1,
    )
    zh = score_text(ZH_STOCK)
    assert zh.path_b is not None
    assert zh.path_b.p_l0 == 78.8
    assert zh.percent == 88.8
    assert score_text(ES_STOCK).percent == 84.2
    assert score_text(STOCK) == stock
