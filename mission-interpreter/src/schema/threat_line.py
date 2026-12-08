"""The pilot's believable-intelligence threat line (`plans/mi-brief-
prose/plan.md` Stage 2) -- turns an enemy coalition's coarse `op_class`
identification categories (plus `filter.type_prior.CoalitionTypePrior.
has_manpads`) into one sentence, never a count or a position. No model,
no judgment: a fixed table, same "code owns facts" posture as
`filter.type_prior` itself.

**Built from every enemy-side `CoalitionTypePrior`, deliberately not
filtered by visibility** -- `filter.type_prior.derive_type_priors` already
walks past every `hidden`/`hiddenOnPlanner`/`hiddenOnMFD`/`lateActivation`
marker (the one deliberate exception to this project's author-only-
knowledge boundary), and the user's own answer settles that this module
must use that unfiltered set rather than narrowing it again: *"knowing
which weapon systems the enemy operates is ordinary intelligence data,
those are generally expected to be operating in enemy controlled
territory. Where exactly, that is a different question"* (explore notes,
"Goal check answers", Q1). What stays hidden is *where* and *how many* --
this module never emits either.

Falls back to the author's own prose (`narrative_threat`) only when no
enemy coalition yields any phrase at all -- option A from the explore
notes' three-way comparison, used only as a last resort; option B (this
module) is what the user picked for the normal case ("yes B, believable
intelligence data")."""

from __future__ import annotations

from filter.type_prior import CoalitionTypePrior

#: `op_class` -> the phrase it contributes, walked in this fixed display
#: order. Every `op_class` not listed here (including `DEFAULT_OP_CLASS`,
#: which covers every aircraft type today -- see `type_prior`'s own
#: module docstring) contributes nothing: never a guessed phrase for an
#: unmapped/irrelevant category.
_OP_CLASS_PHRASES: tuple[tuple[str, str], ...] = (
    ("OP_INFANTRY", "infantry"),
    ("OP_ZU23", "light AAA"),
    ("OP_SPAAG", "self-propelled AAA"),
    ("OP_ARMORED", "armor"),
    ("OP_TRUCK", "technicals"),
)


def build_threat_line(
    type_priors: tuple[CoalitionTypePrior, ...],
    own_side: str | None,
    narrative_threat: str | None,
) -> str | None:
    """One sentence from every enemy-side `CoalitionTypePrior` (every
    coalition in `type_priors` but `own_side`'s own -- `own_side is None`
    treats every coalition as "enemy," the same deny-by-default posture
    `filter.crew_available` already uses when no side is known as ours).
    `None` when there is nothing to say either way (no enemy categories
    and no author text)."""
    phrases: list[str] = []
    manpads = False
    for prior in type_priors:
        if prior.side == own_side:
            continue
        for op_class, phrase in _OP_CLASS_PHRASES:
            if op_class in prior.categories and phrase not in phrases:
                phrases.append(phrase)
        if prior.has_manpads:
            manpads = True

    if not phrases:
        return narrative_threat

    if manpads:
        if "infantry" in phrases:
            phrases = [
                "infantry with MANPADS" if phrase == "infantry" else phrase
                for phrase in phrases
            ]
        else:
            phrases.append("MANPADS")

    return "; ".join(phrases)
