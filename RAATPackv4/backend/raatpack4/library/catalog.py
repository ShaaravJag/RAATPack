"""The tests that can be run from the screens, and what version 4 adds to version 3's list of them."""
from __future__ import annotations

import re
from typing import Any, Dict, List

from ..engine.io.templates import Template, TemplateLibrary
from ..engine.modules import registry
from .errors import LibraryError

READY = ("ideal_ct", "scb", "htidt", "bond", "beam")
# The result an engineer looks for first (SPEC S-2).
MAIN = {"ideal_ct": "CT_index", "scb": "flexibility_index", "htidt": "idt_strength_kPa", "bond": "bond_strength_psi", "beam": "nf50_AASHTO"}
# Points that can be chosen by hand, under the names the calculations use for them.
PICKS = {"scb": {"inflection": "Inflection point"}}
# What to know before loading files.
ABOUT = {"scb": "The end of each curve is trimmed at 0.1 kN, as in version 2. After saving, you can trim the start and choose the inflection point yourself."}
# Whether a test is usually run on cut samples (SPEC section 4, confirmed by the user 2026-12-23).
USUALLY = {"hamburg": "cut", "scb": "cut", "cold_scb": "cut", "dct": "cut", "beam": "cut", "dynamic_modulus": "cut", "bond": "cut",
           "ideal_ct": "compacted", "htidt": "compacted", "apa": "compacted"}


def get(test: str) -> registry.ModuleSpec:
    if test not in READY:
        raise LibraryError("Choose one of the tests: " + ", ".join(registry.get(t).name for t in READY) + ".")
    return registry.get(test)


def dimensions(test: str) -> List[Any]:
    """What is measured on the sample. The air voids are kept apart, because they come from the sample itself."""
    return [f for f in get(test).specimen_inputs if f.key != "air_voids"]


def tests(templates: TemplateLibrary) -> List[Dict[str, Any]]:
    out = []
    for test in READY:
        m = get(test)
        fields = [{"key": f.key, "label": f.label, "decimals": f.dp, "scientific": f.fmt.endswith("E")} for f in m.result_fields]
        fields.sort(key=lambda f: f["key"] != MAIN[test])                # the main result first, the rest in version 3's order
        out.append({"id": test, "name": m.name, "standard": m.standard, "usually": USUALLY[test], "template_kind": m.template_kind,
                    "templates": named_for(test, templates), "x_label": m.x_label, "y_label": m.y_label,
                    "picks": PICKS.get(test, {}), "trim": m.supports_trim, "about": ABOUT.get(test, ""),
                    "dimensions": [{"key": f.key, "label": f.label, "required": f.key in m.required_inputs} for f in dimensions(test)], "results": fields})
    return out


def named_for(test: str, templates: TemplateLibrary) -> List[str]:
    """The templates whose names mention the test. They are only listed first. The engineer always chooses, because the wrong
    template can read a file without any error: version 3's "Default - IDEAL-CT" gives a CT Index of 20,001 for a file whose
    right answer is 116.5.
    """
    m = get(test)
    return [t.id for t in templates.list(m.template_kind) if _letters(m.short) in _letters(t.name)]


def template(test: str, template_id: str, templates: TemplateLibrary) -> Template:
    m = get(test)
    try:
        t = templates.get(template_id)
    except KeyError:
        raise LibraryError("Choose a file template.") from None
    if t.kind != m.template_kind:
        raise LibraryError(f"The template {t.name} is not for {m.name} files.")
    return t


def _letters(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())
