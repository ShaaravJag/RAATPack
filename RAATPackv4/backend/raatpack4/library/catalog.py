"""The tests that can be run from the screens, and what version 4 adds to version 3's list of them."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from ..engine.io.templates import Template, TemplateLibrary
from ..engine.modules import registry
from .errors import LibraryError

DYNAMIC = "dynamic_modulus"               # not a single file and its result, so it has a part of its own: dm.py
READY = ("ideal_ct", "scb", "cold_scb", "dct", "htidt", "bond", "apa", "hamburg", "beam")
# The result an engineer looks for first (SPEC S-2).
MAIN = {"ideal_ct": "CT_index", "scb": "flexibility_index", "cold_scb": "Gf_J_per_m2", "dct": "Gf_J_per_m2", "htidt": "idt_strength_kPa", "bond": "bond_strength_psi", "beam": "nf50_AASHTO",
        "apa": "average_rut_mm", "hamburg": "max_rut_mm"}
# Points that can be chosen by hand, under the names the calculations use for them.
PICKS = {"scb": {"inflection": "Inflection point"},
         "hamburg": {"creep_left": "Left creep slope", "strip_left": "Left stripping slope", "creep_right": "Right creep slope", "strip_right": "Right stripping slope"}}
# The tests that give every wheel all of the results, and its wheels.
WHEELS = {"hamburg": ("left", "right")}
WHEEL_NAMES = {"left": "Left", "center": "Middle", "right": "Right"}        # version 2's reports say "middle" for the wheel its files call "center"
# What the calculation gives besides the results that have a column of their own.
ALSO = {"needs_pick": "still to be confirmed by hand", "picked": "inflection point chosen by hand", "inflection_x": "inflection point (mm)", "inflection_y": "load at the inflection point (kN)", "candidates": "inflection points found (mm)",
        "manual": "a slope chosen by hand", "estimated": "estimated beyond the end of the test", "calculated_rut_mm": "calculated rut (mm)", "measured_rut_mm": "deepest measured rut (mm)", "last_pass": "last pass used",
        "sip_ratio": "stripping slope ÷ creep slope", "strip_location": "pass of the stripping slope", "creep_location": "pass of the creep slope", "tail_success": "a tail could be fitted", "tail_A": "tail A", "tail_B": "tail B (its exponent)",
        "astm_coeffs": "ASTM trendline, from x6 to x1", "wheels": "wheels used"}
# What to know before loading files.
ABOUT = {"scb": "The end of each curve is trimmed at 0.1 kN, as in version 2. After saving, you can trim the start and choose the inflection point yourself.",
         "cold_scb": "Each test stops before the load reaches zero, so the rest of the curve, its tail, is fitted and counted in the fracture energy, as in version 2. After saving, you can leave the tail out for any sample.",
         "apa": "The rut depth of each wheel is its last reading, as in version 2.",
         "hamburg": "The last two readings of each wheel are left out, as in version 2. After saving, you can choose the creep and stripping slopes yourself."}
# Whether a test is usually run on cut samples (SPEC section 4, confirmed by the user 2026-12-23).
USUALLY = {"hamburg": "cut", "scb": "cut", "cold_scb": "cut", "dct": "cut", "beam": "cut", "dynamic_modulus": "cut", "bond": "cut",
           "ideal_ct": "compacted", "htidt": "compacted", "apa": "compacted"}


def get(test: str) -> registry.ModuleSpec:
    if test not in READY:
        raise LibraryError("Choose one of the tests: " + ", ".join(registry.get(t).name for t in READY) + ".")
    return registry.get(test)


def short(test: str) -> str:
    """The short name of a test, for a list."""
    return registry.get(test).name if test == DYNAMIC else registry.get(test).short             # its short name is "E*"


def dimensions(test: str) -> List[Any]:
    """What is measured on the sample. The air voids are kept apart, because they come from the sample itself."""
    return [f for f in get(test).specimen_inputs if f.key != "air_voids"]


def has_tail(test: str) -> bool:
    """Whether the engineer decides if a fitted tail counts in the fracture energy. Only Cold SCB has one."""
    return bool(get(test).extra.get("tail_option"))


def has_several(test: str) -> bool:
    """Whether one machine file tests several samples: a wheel test, with samples under each wheel (SPEC M-4)."""
    return get(test).reader in (registry.READER_APA, registry.READER_HAM)


def at(test: str, x: float) -> str:
    """A place on the curve of a test, in words: a pass of a wheel, or a displacement."""
    return f"pass {int(x) if x == int(x) else x:,}" if test in WHEELS else f"{x:.3f} mm"


def results(test: str) -> List[Dict[str, Any]]:
    """The results of a test and how they are shown: the main one first, the rest in version 3's order."""
    fields = [{"key": f.key, "label": f.label, "decimals": f.dp, "scientific": f.fmt.endswith("E")} for f in get(test).result_fields]
    if test in WHEELS:                                                   # version 3 calls them averages, also in the row of one wheel
        fields = [{**f, "label": f["label"].removeprefix("Average ")} for f in fields]
    return sorted(fields, key=lambda f: f["key"] != MAIN[test])


def compared(test: str, reported: bool = False) -> List[Dict[str, Any]]:
    """The results that stand next to each other, side by side. An APA wheel has only its rut. `reported` leaves out what versions 2 and 3
    show on the screen but not in a report, such as the SCB strength, whose unit is doubtful (D-11)."""
    if test == "apa":
        return [{"key": "rut_mm", "label": "Rut Depth (mm)", "decimals": 2, "scientific": False}]
    only = {f.key for f in get(test).result_fields if f.report or not reported}
    return [c for c in results(test) if c["key"] in only]


def wheel_values(test: str, outcome: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """The results of one file, by wheel. A test without wheels has one, with an empty name, and so has a wheel test that could not be calculated."""
    if test in WHEELS:
        found = {side: outcome[side] for side in WHEELS[test] if side in outcome}
    elif test == "apa":                     # a wheel that was not used has no rut
        found = {side: {"rut_mm": outcome[f"{side}_rut_mm"]} for side in WHEEL_NAMES if outcome.get(f"{side}_rut_mm") is not None}
    else:
        found = {}
    return found or {"": {} if has_several(test) else outcome}


def tests(templates: TemplateLibrary) -> List[Dict[str, Any]]:
    out = []
    for test in READY:
        m = get(test)
        out.append({"id": test, "name": m.name, "standard": m.standard, "usually": USUALLY[test], "template_kind": m.template_kind,
                    "templates": named_for(test, templates), "x_label": m.x_label, "y_label": m.y_label,
                    "picks": PICKS.get(test, {}), "trim": m.supports_trim, "tail": has_tail(test), "several": has_several(test), "wheels": WHEELS.get(test, ()), "one_file": m.single_export, "criteria": m.extra.get("passfail_label", ""), "about": ABOUT.get(test, ""),
                    "dimensions": [{"key": f.key, "label": f.label, "required": f.key in m.required_inputs} for f in dimensions(test)], "results": results(test)})
    return out


def named_for(test: str, templates: TemplateLibrary) -> List[str]:
    """The templates whose names mention the test. They are only listed first. The engineer always chooses, because the wrong
    template can read a file without any error: version 3's "Default - IDEAL-CT" gives a CT Index of 20,001 for a file whose
    right answer is 116.5.
    """
    m = get(test)
    return [] if m.template_kind is None else [t.id for t in templates.list(m.template_kind) if _letters(m.short) in _letters(t.name)]


def template(test: str, template_id: str, templates: TemplateLibrary) -> Optional[Template]:
    m = get(test)
    if m.template_kind is None:             # a wheel test's machine always writes the same columns
        return None
    try:
        t = templates.get(template_id)
    except KeyError:
        raise LibraryError("Choose a file template.") from None
    if t.kind != m.template_kind:
        raise LibraryError(f"The template {t.name} is not for {m.name} files.")
    return t


def _letters(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())
