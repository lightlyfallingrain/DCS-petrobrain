"""The act/confirm/say-again confidence bands and the confirm-band pending
state.

**What lives here, and what deliberately does not.** `audio-adapter`'s
`command_matcher.py` owns everything mechanical -- normalise, anchor a
verb, fuzzy-match a phrase, check separation -- and body-layer never
imports it (module independence: the world-model seam is the sole
sanctioned in-process cross-subproject import). This module owns the
other half: given a match already resolved (`token`, `match_ratio`,
`verb_anchored`, `ambiguous` -- `audio_adapter.command_matcher.MatchResult`'s
shape, reproduced here as plain arguments so body-layer holds no copy of
that module or of `vocabulary.py`'s phrase table), decide whether to act,
ask, or say again, and track the one piece of state a confirm question
needs between two calls.

**Behaviour constants only** -- `VERB_FLOOR`/`MATCH_FLOOR`/`SEPARATION_MIN`
are matching constants and stay in `audio-adapter/src/command_matcher.py`,
not duplicated here.

**Four behaviours this module exists to get right:**

1. **Silence and "say again" answer different questions.** A clip the
   adapter's own signal-level gate rejected (too short, too quiet) never
   reaches this module at all -- there is no `handle_transcript` call for
   it. Everything here assumes a transcript that *was* speech; "say
   again" (`render_say_again`, `belief.speech`) is only for speech that
   was not understood.
2. **Ambiguous is never a silent best guess.** `ambiguous=True` always
   goes to the confirm band, however high `match_ratio` is -- see
   `classify_response`'s `AMBIGUOUS` case, checked before any floor
   comparison.
3. **Affirm/negative are valid only while a confirmation is pending.**
   `classify_yes_no` is consulted only by `belief.crew_console.
   CrewConsole.handle_transcript` while `self._pending_confirmation` is
   set; outside that window the same words ("yes", "no", ...) are just
   ordinary transcripts and fall through like anything else unmatched.
4. **Unmatched transcripts fall through unchanged.** `verb_anchored=False`
   is this module's signal for "not a command attempt at all" -- the
   caller routes it to the existing `handle_line`/`parse_utterance`/
   escalation path, which this module has no opinion on and does not
   touch."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import tuning
from belief.utterance import PartialParse

#: Grounding: the measured confidence distribution in
#: `audio-adapter/research/2026-09-19-corpus-bench-results.md` -- prompted
#: (`--prompt`, `small.en`) correct answers ran 0.60-0.95, mean 0.82; the
#: two failures sat at 0.58 and 0.66, so no clean separator exists.
#: **Meaningful only while `--prompt` is in use** -- unprompted, correct
#: and incorrect confidence ranges overlap almost entirely.
#:
#: **Compared against `confidence` alone, not `confidence * match_ratio`**
#: (user's rule): the figure is measured on confidence, and a product of
#: two sub-1 quantities is systematically lower than either factor, which
#: pushes commands that should act into the confirm band.
#:
#: STT confidence at or above which a matched command acts without asking "confirm?", kept above
#: `CONFIRM_FLOOR` and at or below `ACT_FLOOR_CANCEL` (the loader does not check that ordering) --
#: below the measured 0.60 because at 0.60 the pilot got many "confirm?" requests per mission
#: for commands that were mostly heard right (`docs/acceptance/2026-10-31-sortie-feedback.md`). A
#: judgement value: tune it from the `--speech-log` rows.
ACT_FLOOR: float = tuning.real(
    "belief.voice_commands.ACT_FLOOR", 0.45, lo=0.2, hi=0.95, status="judgement"
)

#: A state-destroying token (`CANCEL_TOKENS`): a mishearing that lands on
#: it silently ends standing state, and the readback naming what was
#: cancelled arrives after it is already gone. So it gets a higher bar,
#: not a different mechanism -- a marginal cancel goes to the confirm
#: band. **Not independently measured** -- `ACT_FLOOR` plus a fixed
#: margin, and that relationship (not the number itself) is the only
#: thing grounding it. Compared against `confidence` alone, same as
#: `ACT_FLOOR`.
#:
#: STT confidence at or above which a state-destroying command (`CANCEL_TOKENS`) acts without
#: asking "confirm?" -- moves with `ACT_FLOOR`,
#: keeping a margin above it. Must stay at or above `ACT_FLOOR`.
ACT_FLOOR_CANCEL: float = tuning.real(
    "belief.voice_commands.ACT_FLOOR_CANCEL", 0.60, lo=0.2, hi=0.99, status="judgement"
)

#: Every token that *destroys* standing state, and therefore every token
#: held to `ACT_FLOOR_CANCEL`. A set rather than a comparison against one
#: name, so a new state-ending token cannot silently inherit the ordinary
#: floor -- a mis-heard "stop watch" is exactly as destructive as a
#: mis-heard "cancel task", and the reason the higher floor exists does
#: not care which mode is being ended.
#:
#: **`silence`** does not destroy a `belief.tasks.PendingIntent`, but a
#: misfire is arguably worse -- it is Petrovich going quiet, under this
#: project's chosen "absolute silence, including urgent callouts"
#: semantics (`belief.crew_console.CrewConsole._handle_silence`), near
#: something the player never asked to stop hearing about. The name is
#: narrower than the set it labels: the set is "the higher floor for an
#: asymmetric-cost misfire".
#: **`drop_target`/`disengage`**: `drop_target` destroys the standing
#: `attack_target` task (and the selection with it) exactly as `cancel_
#: watch` destroys a `watch_contact` task; `disengage` destroys the run's
#: own phase (`AttackRunState`). Both are a mishearing away from ending
#: state a misfire cannot cheaply undo, the identical reasoning every
#: other member of this set carries.
CANCEL_TOKENS: frozenset[str] = frozenset(
    {
        "cancel_task",
        "cancel_scan",
        "cancel_watch",
        "silence",
        "drop_target",
        "disengage",
    }
)

#: The two handover tokens, both exempt from the ordinary act/confirm/say-again
#: floors below: **neither ever answers "confirm?"** (a false takeover
#: means he ignores the player's own stick; the recovery is one phrase
#: that always acts, not a second question). `i_have_controls` acts at
#: *any* matched confidence (any confidence `token is not None` implies,
#: since `audio_adapter.command_matcher` already cleared `MATCH_FLOOR`
#: upstream); `you_have_controls` acts from `CONFIRM_FLOOR` up (user's
#: choice), "say again" below it, same
#: `classify_response`'s own docstring on why floors compare against
#: `confidence` alone. When the two are confused with each other
#: (`ambiguous=True` and the best-guess `token` is one of this pair --
#: the two phrases are near-reverses of each other, the realistic
#: confusion `audio_adapter.command_matcher` would raise), the ambiguous
#: pair resolves to a release while Petrovich flies (the safe-side
#: reading: handing back is safe even if misheard, taking is not) and
#: "say again" otherwise (nothing to resolve safely if he is not even
#: flying).
HANDOVER_TOKENS: frozenset[str] = frozenset({"you_have_controls", "i_have_controls"})

#: Below this, nothing fires and Petrovich asks the player to say it
#: again (`belief.speech.render_say_again`) rather than guessing or
#: sitting silent. **Not measured** -- the bench has no data point for
#: "a verb-anchored, phrase-matched attempt that should be asked about
#: rather than rejected outright" -- picked low enough that a real attempt
#: is offered a confirm rather than an immediate reject. Compared against
#: `confidence` alone, same as `ACT_FLOOR`.
#:
#: STT confidence below which a matched command gets "say again" instead of "confirm?" -- moves
#: with `ACT_FLOOR`, so the confirm band keeps some width below the
#: act bar. Must stay below `ACT_FLOOR`.
CONFIRM_FLOOR: float = tuning.real(
    "belief.voice_commands.CONFIRM_FLOOR", 0.30, lo=0.0, hi=0.9, status="judgement"
)

#: How long a confirm-band question stays open before it is dropped
#: silently, the same as an unrecognised answer.
#: **Not measured end to end**, but not a bare guess: adding up the round
#: trip the window has to cover shows why 8.0 s is too tight. The window starts
#: when the question is *decided*, not when the pilot hears it, and it has
#: to cover TTS synthesis (<1 s, `audio-adapter/ROADMAP.md`), playback of
#: the question itself (~1.5 s), the pilot hearing it, deciding, holding
#: PTT and speaking (2-3 s while also flying), Whisper `small.en`
#: recognition (p90 1.46 s, max 1.68 s -- `audio-adapter/research/
#: 2026-09-19-whisper-model-sweep.md`), and one 1.0 s body poll interval.
#: That is ~6.5-7.5 s with nothing going wrong, i.e. inside the noise of
#: an 8.0 s window. 15.0 s leaves real headroom for a pilot who is busy
#: without leaving a "cancel everything" question hanging long enough to
#: be answered by accident. Revise from a sortie, not from this comment.
CONFIRM_WINDOW_S: float = 15.0

#: How long *after* a confirm question expires a bare yes/no answer is
#: still recognised as a (late) answer rather than treated as free speech.
#: It never commits the command -- the question is gone -- it only decides
#: whether Petrovich says "Say again?" or escalates the word to the brain
#: layer. Escalating would let a late "yes" reach `_handle_utterance`, the
#: decider find no command in it, and the answer to "cancel everything,
#: confirm?" come back as "Unable, no such command." -- which reads as the
#: command being rejected, not as the question having timed out.
CONFIRM_LATE_ANSWER_GRACE_S: float = 20.0

#: Words that commit a pending confirm-band command, checked only while
#: one is pending (behaviour #3 above). A small, stable, body-owned
#: vocabulary -- not a copy of `audio-adapter`'s command phrase table (that
#: table is unrelated: it names *commands*, this names *answers to a
#: yes/no question*, a different and much smaller closed set that belongs
#: to body's own confirm-band behaviour). `"roger"` is standard radio
#: usage for "understood/affirmative".
#:
#: **`"confirm"` is in here because the question itself asks for it.**
#: `belief.speech.render_confirm_request` renders "<X>, confirm?", and
#: echoing the operative word back is the most natural possible answer;
#: without it the band is unanswerable for anyone who answers in the
#: question's own terms. The colloquial affirmatives alongside it
#: ("yeah"/"yep"/"ok"/"okay"/"correct") follow the same reasoning: the set
#: is consulted only inside an open confirm window, so widening it cannot
#: collide with any command, *given* `classify_yes_no`'s verb-anchor
#: rule below -- an "okay" that opens a sentence is not an answer, and an
#: ordinary "okay" outside the window reaches `classify_response`
#: untouched. The window alone is not enough: a classifier reading only
#: the first word would eat "okay watch that truck at three o'clock" as a
#: late answer.
_AFFIRM_WORDS: frozenset[str] = frozenset(
    {
        "affirm",
        "affirmative",
        "confirm",
        "confirmed",
        "correct",
        "ok",
        "okay",
        "roger",
        "yeah",
        "yep",
        "yes",
    }
)

#: Words that discard a pending confirm-band command. `"disregard"` here
#: is the same English word `audio-adapter`'s `vocabulary.py` also lists as
#: a `cancel_nevermind` phrasing -- not a collision, a deliberate
#: context-gated overload (these pseudo-words are valid only while a
#: confirmation is pending): the two meanings
#: never compete, because this set is consulted only inside that window
#: and `cancel_nevermind` is matched by the adapter outside it.
#:
#: **That non-competition survives only because a bare answer word is
#: classified before `verb_anchored` is consulted** (`classify_yes_no`,
#: rule 1). "Disregard" matches `cancel_nevermind` at ratio 1.00 in the
#: real matcher, and `roger`/`ok`/`okay`/`negative`/`nope`/`belay` all
#: clear its `VERB_FLOOR` of 0.5 on fuzzy similarity to real verbs
#: ("roger" against "report", 0.55). Gating every word on the anchor would
#: break `roger` and `negative` -- hence the ordering below in the code
#: and this paragraph next to the set.
_NEGATIVE_WORDS: frozenset[str] = frozenset(
    {"negative", "no", "nope", "disregard", "belay"}
)

YesNo = Literal["affirm", "negative", "other"]


#: How many words a transcript may carry and still be an *answer* rather
#: than speech. "Yes", "roger that", "yes do it", "affirmative go ahead"
#: are all answers a pilot plausibly gives; nothing longer reads as one.
#: A round number, not a measurement. It only ever decides the *unanchored
#: multi-word* case -- a bare answer word is settled before it is reached,
#: and an anchored one by the anchor -- so being approximately right is
#: enough for what it does.
_MAX_ANSWER_WORDS: int = 4

#: Words that may ride along with a bare answer without stopping it being
#: one -- "roger that", "yes sir". Needed only by rule 1 below, and only
#: because rule 1 must hold against an anchored transcript: "roger that"
#: anchors a verb, so without this it would fall to rule 2 and be read as
#: a command. Deliberately tiny and closed; an unlisted word makes the
#: transcript a sentence, which is then rules 2 and 3's business.
_ANSWER_FILLER_WORDS: frozenset[str] = frozenset({"that", "sir", "copy", "please"})


def classify_yes_no(transcript: str, matched_command: bool = False) -> YesNo:
    """Whether `transcript` is an affirm/negative *answer* to a confirm
    question, after a minimal local normalisation (lowercase, strip
    punctuation) -- deliberately not `audio-adapter`'s `vocabulary.
    normalize_for_match` (module independence: this module holds no import
    of that subproject), and deliberately exact rather than fuzzy: this
    vocabulary is a dozen short, common words, not a 39-entry phrase
    table.

    **Three rules in a fixed order, each covering a hole the others
    leave.** Every plausible single rule breaks a case another one gets
    right, so this is their union:

    1. **The whole transcript is answer words (bar `_ANSWER_FILLER_WORDS`)
       -> that answer**, checked first and without consulting
       `matched_command`. "Yes", "roger", "negative", "disregard", "roger
       that" are answers by inspection and nothing may overrule that. The
       ordering is load-bearing, not stylistic: "disregard" resolves to
       `cancel_nevermind` at ratio 1.00 in the real matcher, so checking
       the matcher first would break it, along with bare "roger" and
       "negative".
    2. **Otherwise, the matcher resolved a real command token -> not an
       answer.** "Okay scan left" resolves to `scan_left` and is a command
       however short. **`matched_command`, not `verb_anchored`**: the
       anchor is computed from the transcript's *first word alone*, so
       "roger wilco", "negative hold off", "nope hold on" and "belay that
       order" all anchor on their opening answer word while resolving no
       token at all -- gating on the anchor would intercept every one of
       them before rule 3 could accept it, and the pilot would get "Say
       again?" to a perfectly ordinary answer. A resolved token is a
       statement about the whole utterance, which is what this rule needs.
    3. **Otherwise, first word in an answer set and at most
       `_MAX_ANSWER_WORDS` long -> that answer.** Requiring *every* word
       to be an answer word instead would reject "yes do it", "roger
       wilco", "affirm execute" -- and inside an open window a rejected
       answer is not a "say again", it silently discards the pending
       command, so for "cancel everything, confirm?" the cancel would
       simply not happen. The length cap is what stops "okay watch that
       truck at three o'clock" being read as an answer when the matcher
       resolves nothing from it.

    A caller with no matcher verdict (the `!voice` harness, a direct test)
    leaves `matched_command=False`: permissive, and correct for them,
    since nothing there is competing with a command match.

    Mixed answers ("yes no") are `"other"` deliberately: two conflicting
    answer words are exactly the case where guessing is worse than asking
    again."""
    stripped = "".join(
        char for char in transcript.strip().lower() if char.isalnum() or char == " "
    )
    words = stripped.split()
    if not words:
        return "other"
    has_affirm = any(word in _AFFIRM_WORDS for word in words)
    has_negative = any(word in _NEGATIVE_WORDS for word in words)
    if has_affirm and has_negative:
        return "other"
    bare = [word for word in words if word not in _ANSWER_FILLER_WORDS]
    if bare and all(word in _AFFIRM_WORDS for word in bare):
        return "affirm"
    if bare and all(word in _NEGATIVE_WORDS for word in bare):
        return "negative"
    if matched_command or len(words) > _MAX_ANSWER_WORDS:
        return "other"
    first = words[0]
    if first in _AFFIRM_WORDS:
        return "affirm"
    if first in _NEGATIVE_WORDS:
        return "negative"
    return "other"


@dataclass
class PendingConfirmation:
    """The one piece of state a confirm-band question needs between two
    `handle_transcript` calls: which token was proposed, what to call it
    if the player never answers and it needs re-describing, and when it
    was asked (for `CONFIRM_WINDOW_S` expiry).

    `slots` carries a command's parsed slot set across the confirm round trip --
    without it, a `scan_bearing_deg`/`report_bearing_deg`/`follow` command
    that lands in the confirm band would lose its qualifiers the moment
    the player says "affirm", since `handle_command` is called again on
    commit with no other way to recover them.

    `contact_pick` (an `ASK` with exactly one candidate still present
    confirms the survivor rather than acting on it) is a second,
    mutually-exclusive payload for a confirm question that resolves a
    *contact reference*, not a command token -- "only one left" must still
    be confirmed, never silently acted on, since "only one left" is not
    the same as "the pilot meant this one". `token` is meaningless when this
    is set (`belief.crew_console.CrewConsole.handle_transcript`'s affirm
    branch checks `contact_pick` first); kept as a plain `(contact_id,
    belief.utterance.PartialParse)` tuple rather than a new dataclass --
    the parse already carries the escalated intent (`set_attention`'s
    `attention_level`, or `describe_contact`) to re-run once a single id
    is confirmed, via `dataclasses.replace(parse,
    referenced_contact_id=contact_id)`."""

    token: str | None
    description: str
    pending_since_sim: float
    slots: dict[str, int | str] | None = None
    contact_pick: tuple[str, PartialParse] | None = None
    #: The OBSERV-off confirm flow -- a third, mutually-exclusive payload: a `look <where>`
    #: issued while OBSERV is off, waiting on the confirm band's own
    #: "Need observ, confirm?" rather than a command token to re-dispatch
    #: as-is. `token` is meaningless when this is set (`belief.
    #: crew_console.CrewConsole.handle_transcript`'s affirm branch checks
    #: this before `contact_pick`/`token`) -- carries the original `look`
    #: command's own parsed `where`/`distance_km` slots across the
    #: confirm round trip, unchanged, the same way `slots` carries
    #: `scan_bearing_deg`/`follow`'s qualifiers across it.
    observ_request: dict[str, int | str] | None = None


Disposition = Literal["fallthrough", "confirm", "say_again", "act"]


@dataclass(frozen=True)
class BandDecision:
    """What `classify_response` decided to do with one already-matched
    transcript, outside of any pending-confirmation handling (that is
    `belief.crew_console.CrewConsole.handle_transcript`'s own job, since
    it is the thing holding the pending state across calls)."""

    disposition: Disposition
    #: Set for `"confirm"` and `"act"` only -- the token to confirm/act
    #: on. Always `None` for `"fallthrough"`/`"say_again"`.
    token: str | None = None


def classify_response(
    token: str | None,
    match_ratio: float,
    confidence: float,
    verb_anchored: bool,
    ambiguous: bool,
    *,
    has_controls: bool = False,
) -> BandDecision:
    """The band decision for one matched transcript -- `audio_adapter.
    command_matcher.MatchResult`'s fields plus the transcript's own STT
    confidence.

    **Gates confidence and match ratio independently, never as a product**
    (user's rule). The two quantities answer
    different questions -- "did I hear you clearly?" and "is that a
    command I know?" -- and multiplying them destroys the distinction:
    `0.9 * 0.5` and `0.5 * 0.9` give the same product for opposite
    situations. `ACT_FLOOR`/`CONFIRM_FLOOR`/`ACT_FLOOR_CANCEL` below are
    therefore compared against `confidence` alone. `match_ratio` is still
    accepted here (signature parity with `MatchResult`/`handle_transcript`'s
    seven-field seam) but plays no role in this function's own floor
    comparisons: by the time `token` is non-`None`, `match_ratio` has
    already cleared `audio_adapter.command_matcher.MATCH_FLOOR` (0.6)
    upstream -- a second body-side threshold on the same quantity would
    just re-penalise something already filtered. (If a genuine need for a
    second, body-side match threshold ever emerges, it should be added and
    justified on its own terms, not smuggled back in as a product.)

    Order matters and mirrors the module docstring's four behaviours:
    not-a-command-attempt is checked first (behaviour #4) -- `verb_anchored
    =False` routes to `"fallthrough"`, which is also this module's
    implicit route into the brain layer ("heard clearly, no command
    match" -> brain, beside the explicit wake word). Then ambiguity unconditionally forces a confirm (behaviour #2,
    checked before any floor comparison so a high ratio can never buy its
    way past it). Then a verb-anchored-but-unresolved match (no phrase
    cleared `MATCH_FLOOR`, or an illegal bearing was detected) always says
    again, never falls through to the brain -- the player plainly tried to
    issue a command, so "say again" is the right question, not free-speech
    routing (only speech with no verb anchor at all goes to the brain).
    Only then does a genuine single candidate get confidence-compared,
    with `HANDOVER_TOKENS`'s own branch checked first -- ahead of the
    ordinary floor comparison,
    since neither handover token ever uses `ACT_FLOOR`/`ACT_FLOOR_CANCEL`
    or answers "confirm?" at all. `has_controls` is read only by that
    branch; every other token ignores it."""
    if not verb_anchored:
        return BandDecision(disposition="fallthrough")
    if ambiguous:
        assert token is not None  # command_matcher always names a best candidate
        if token in HANDOVER_TOKENS:
            if has_controls:
                return BandDecision(disposition="act", token="i_have_controls")
            return BandDecision(disposition="say_again")
        return BandDecision(disposition="confirm", token=token)
    if token is None:
        return BandDecision(disposition="say_again")

    if token in HANDOVER_TOKENS:
        if token == "i_have_controls" or confidence >= CONFIRM_FLOOR:
            return BandDecision(disposition="act", token=token)
        return BandDecision(disposition="say_again")

    floor = ACT_FLOOR_CANCEL if token in CANCEL_TOKENS else ACT_FLOOR
    if confidence >= floor:
        return BandDecision(disposition="act", token=token)
    if confidence >= CONFIRM_FLOOR:
        return BandDecision(disposition="confirm", token=token)
    return BandDecision(disposition="say_again")
