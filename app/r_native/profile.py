"""R-Native profile flag (D-COEXIST). Default off.

``AI_CHECK_R_NATIVE`` uses the same unset / empty / ``1``/``true``/``yes``/``on``
parse as ``app.h_n_livedonly_mixprec._flag_enabled``. Unset, empty, and
false-ish values stay off. Unknown strings stay off.

``PROFILE_ID`` names the slice5 Fast-DetectGPT adapter envelope. The flag
``AI_CHECK_R_NATIVE`` is unchanged and defaults off. Fail-closed,
scored, and unscored responses still use this id. Changing any BOM
field (see ``app.r_native.bom``) is a new profile identity and must
not reuse this id. This module does not fetch weights and does not
score text.
"""

from __future__ import annotations

from app.h_n_livedonly_mixprec import _flag_enabled

FLAG_AI_CHECK_R_NATIVE = "AI_CHECK_R_NATIVE"
PROFILE_ID = "r-native-slice5-fdgpt-adapter-001"


def is_r_native_enabled() -> bool:
    """True only when the R-Native profile flag is explicitly on."""
    return _flag_enabled(FLAG_AI_CHECK_R_NATIVE, default=False)
