# Voice Recognition & Command Matching

- **Phrase scoring requires word-sequence matching, not character-sequence matching.** Early approach using whole-string character-level difflib (`SequenceMatcher` over the full normalized transcript) inflated scores for arbitrary speech with short-word overlap — "look at that" scored 0.727 against "scan_ahead", "watch out" scored 0.636 against "watch_nearest", both clearing action threshold under normal recognition confidence. Word-sequence scoring (SequenceMatcher over word lists, exact word matches score 1.0, character credit for equal-length "replace" opcodes only, divided by `max(len(heard), len(phrase))`) filters false positives while preserving real mishearings (e.g., "skin bearing 315" for "scan bearing 315"). This matters because fuzzy matching is a load-bearing defense in voice recognition against misheard words, and the right metric determines whether you catch mishearings or false-execute arbitrary speech (Inbound Speech Stage 2 review finding).

- **Seven fields required to distinguish three behavioural outcomes when command matcher returns `token=None`.** When a transcript fails to match any command token, body-layer must distinguish three distinct cases: (a) not a command attempt at all — fall through to the brain layer, (b) verb-anchored but no phrase matched — always prompt "Say again", (c) ambiguous match on best candidate — always prompt for confirmation. Two fields cannot encode three outcomes without fragile magnitude-based conventions (e.g., `match_ratio < -1` to encode ambiguity). Solution: explicit boolean fields `verb_anchored` and `ambiguous` in the transcript payload. This prevents future "maybe" outcomes being silently conflated with existing ones, and is why Decision 6's seam table (Inbound Speech plan) was updated from a three-field row to a seven-field row during Stage 2 implementation (Inbound Speech Stage 2 implementation discovery).

- **Gating floors must be compared against the quantity they were derived from, not a transformed version.** `ACT_FLOOR = 0.60` was derived from Stage 1's measured STT confidence distribution (correct answers: 0.60–0.95). An early implementation applied this floor to `confidence * match_ratio` — a product of two sub-1 quantities whose range is systematically lower than either input. Four real corpus clips put two commands in the confirm band despite having confidence values above 0.60, because the product (e.g., 0.78 * 0.83 = 0.65) was being compared against a floor measured on the confidence input (0.60) alone. The fix: `ACT_FLOOR` gates `confidence` directly; `match_ratio` stays in the wire signature for seam parity but does not gate. Lesson: when tuning a threshold floor, ensure the derivation (what distribution/scenario the number came from) matches the application (what quantity it gates). Off-by-one in dimensionality hides constant mistuning as "the implementation is wrong" when the constant itself is sound (Inbound Speech Decision 4 REVISED AGAIN, DoD 2026-09-20).

- **Interrupt-only responses require a separate communication path from speech output.** `stop_talking` initially rode the speech channel via `push_speech(..., urgent=True)` which worked end-to-end but produced "Copy." as a side effect — the interrupt was the delivery mechanism and speech was incidental. Removing the speech requires a separate interrupt-only path: `POST /audio/stop` → `AudioSink.interrupt()` → clear queue and stop in-flight playback, with zero speech output. This required explicit routing across all three subprojects (aircraft-layer new endpoint, audio-adapter new route, body-layer `stop()` call instead of `_print`). Lesson: when a feature requires "do X without any output," it is a separate semantic layer from "do X and speak about it"; design for interrupt-only paths explicitly rather than trying to compose them from the output channel (Inbound Speech Stage 3 follow-up, Decision 5 REVISED, 2026-09-20).

- **A structurally-complete trigger can still have near-zero practical value, and the arithmetic
  that shows it is cheap to run before shipping.** Watch-reporting's engagement-envelope warning is
  gated on believed classification (correct, no-omniscience-safe design), but doing the actual
  recognition-range-vs-weapon-range arithmetic for a SHORAD threat (the case it targets) showed the
  naked-eye/binocular optics available today only recognise the class at 13–47% of the way into a
  Shilka-class envelope — so the warning was going to fire from deep inside the danger zone, not at
  its edge, regardless of how correct the trigger logic was. The design was still worth shipping
  (accepted by the user with the caveat recorded), but the caveat only exists because someone ran
  the numbers instead of assuming "the trigger is correct" meant "the trigger is useful." Lesson:
  when a feature's value depends on a second, separately-tunable quantity (here: optic
  magnification), compute the actual margin against realistic inputs before or during design, not
  after a sortie reveals it — a few lines of arithmetic against already-known constants is far
  cheaper than a live-flight surprise (watch-reporting plan Decision 4d, 2026-09-24).

- **A locked user-specified phrase can land exactly on a derived threshold's boundary, with no
  override mechanism available to fix it.** `VERB_ANCHOR_WORDS` is strictly derived from the first
  word of every phrase in `PHRASES` (by design, no hand-override list). Adding the user's locked
  phrase "weapons armed"/"weapons safe" (BL-B66) made "weapons" a verb-anchor word, and
  `difflib.SequenceMatcher(None, "tanks", "weapons").ratio() == 0.5` — exactly `VERB_FLOOR`, the
  same boundary collision `vocabulary.py` already avoided once (dropping "attack" to avoid
  colliding with "engage"), except this time the colliding word came from the user's own exact
  wording and could not be swapped out. The phrase-sequence score still rejects the adversarial
  sentence end to end (`token` stays `None`), so the cost is contained to one flag flipping on one
  intermediate signal — but it is a real, measured cost, not a false alarm, and derivation rules
  with no override escape hatch will eventually collide with a locked requirement that has nowhere
  else to go (9k113-effectors implementation, 2026-10-21).

- **A single global fuzzy-match floor that was fine for a vocabulary of long, distinctive verbs
  gets riskier with every short verb added to it, and nothing in the mechanism itself flags the
  trend.** `VERB_FLOOR = 0.5` already deliberately admits two collisions (`"skin"`→`scan`,
  `"walk"`→`look`) by design. Adding `"look"`/`"sight"` as new 9K113-specific verbs (BL-B89 Stage
  2) added two more at full confidence (`"book"`/`"cook"`/`"hook"`/`"took"` vs `"look"`,
  `"fight"`/`"sighted"` vs `"sight"`) without the floor itself changing — each new short, common
  word added to the vocabulary makes the *next* English word more likely to clear the same fixed
  threshold, since `difflib` ratios on short strings swing in bigger steps per character. Push-to-
  talk discipline keeps the practical risk low today, but the floor gives no signal that the
  collision surface is growing as the vocabulary does — worth a `tools/stt_bench.py` corpus check
  whenever a new short verb is added, not just when a collision is first noticed by inspection.

- **Fixing where a transcript is routed does not fix what the receiving grammar can do with the
  text it still contains.** `[[AA-B7]]` correctly made a wake-prefixed transmission reach brain
  escalation instead of "say again" (`command_matcher.opens_with_wake_word`, checked before verb
  anchoring) — the Reviewer verified that routing chain in full. But the escalated transcript is
  never stripped of the wake-word prefix, and the receiving side,
  `belief.utterance.parse_utterance`, matches with **start-anchored** regexes
  (`^where(?:'s| is| was)\s+...`). `"Petrovich, where is mark one?"` still fails to match
  (`matched_intent=None`) where `"where is mark one?"` (unprefixed) succeeds — measured directly,
  not inferred. The pilot gets a different wrong answer ("Unable, no such command.") instead of the
  old wrong answer ("say again"), and a flight test against the literal sortie-log sentence reads
  as the fix having failed. Lesson: when a fix changes *where* a string goes, re-run it through
  whatever the destination actually does with that string — a routing fix verified end-to-end by
  tracing code is not the same claim as "the destination's own grammar still applies to this
  text," and nothing short of running the destination's parser against the exact string catches
  the gap. (`[[BL-B100]]`, found by DoD, 2026-10-25.)

- **A bare single-word command is exactly the shape most likely to fuzzy-collide with an
  existing verb, and the collision can predate the new word by months.** Adding HVRT's bare
  direction words (`left`/`right`/`forward`/`back`/`hold`/`up`/`down`, BL-16 Stage P2b) surfaced
  that a lone "right" already scored `difflib.SequenceMatcher(None, "right",
  "sight").ratio() == 0.8` — above `VERB_FLOOR` — and fuzzy-anchored onto `_POINT_VERBS`,
  resolving as `point`'s own `relative` slot before the generic phrase table (where
  `hvrt_translate_right` lives) was ever reached. The collision existed from the moment "sight"
  became a verb anchor; it only became visible once something needed a bare "right" to resolve to
  anything else. Fixed by checking the new bare single-word commands as an exact, whole-transcript
  match ahead of every fuzzy branch, rather than narrowing `_POINT_VERBS`' own tolerance (which
  would have risked regressing its calibrated "look"/"sight" matching). General shape: before
  adding any bare (unanchored) single-word token to this vocabulary, check it against every
  existing verb anchor with the matcher's own ratio function, not just against other bare words —
  a word's own fuzzy radius doesn't care whether the words on each side were designed together
  (`plans/flight-control/implementation.md`, Stage P2a/P2b Notable Discoveries, 2026-11-16).

- **A plan's internal contradiction sits at the seam between sections, not inside one.** Twice in the detection-cones slice-2 series (2B, 2C), the literal wording of an Implementation Plan step said one thing while an earlier "hard part" section in the *same document* had already established the opposite: 2B's step 9 called `FULL_GAZE` a no-op while hard part 3 (and the real 130° cockpit envelope) made that false for the 90–130° band; 2C's step 12 read as a static commanded wedge while hard parts 1 and 2a required a commanded sector to itself sub-cycle. Both were caught only because the implementer cross-referenced sections rather than executing the literal step — a single-section read of either plan would have shipped the contradiction. Lesson: a plan review (self- or Reviewer-driven) should explicitly check the Implementation Plan's steps against the earlier discussion sections' own stated constraints, not just against CLAUDE.md invariants — the defect class this project keeps finding lives in that gap, not in either section read alone.

- **A new fixed-pattern matcher introduced beside an existing fuzzy one does not have to inherit
  the fuzzy matcher's tolerance on day one, but the choice has a measurable shelf life.**
  `[[BL-17]]`'s rule-pattern grammar ships as full-consumption, exact-literal matching (no
  character-level tolerance on a rule's own words), a deliberate scope-down from the plan's
  original design of reusing the legacy fuzzy word-sequence scorer. Verified acceptable for the
  one shipped rule by running real transcripts through it: filler words and punctuation are
  already stripped before a rule sees the text, and the rule's own literals ("turn"/"left"/
  "right") are short, common words the whisper prompt already biases toward. The gap is real
  but narrow today — a single mis-transcribed literal word (not a filler insertion, not a digit
  format issue) has no tolerance at all. The tradeoff gets worse as literal phrasing gets longer
  and more varied (the scan/report/watch commands queued for later porting stages), so this is
  exactly the kind of scope decision that needs to be re-measured, not just re-approved, once the
  phrase length changes materially — "it worked for one short rule" is not evidence it works for
  the next eighty.

- **The predicted shelf life above was reached at the very next porting stage, and running the
  real collision check (not reasoning about it) found collisions a rename cannot cleanly fix.**
  `[[BL-17]]` Stage 3a added near-miss tolerance to a rule's own literal words (D13); Stage 4's
  18-rule flight-control port then ran the real `compile_rules` collision check against the real
  pattern set and found **five genuine, measured collisions**, not zero: `set_speed`/
  `altitude_step` collide because "speed two zero zero" fuzzy-resolves `altitude_step`'s own
  `<direction:climb|descend>` word-set to "descend" at exactly the repair floor (`ratio("speed",
  "descend") == 0.5`); `level_off`/`straight` each collide with an *existing legacy* command
  (`observ_off`, `point`/`hvrt_translate_right`) at 0.75–0.8. None of the five are an artifact of
  this stage's own code — they are real properties of the shipped vocabulary once fuzzy tolerance
  is added to it — and three of the five require a product decision (rename or accept) rather
  than a code fix, which is exactly why the Implementer correctly declined to rename anything
  unilaterally and left them for whoever picks up the next stage. The existing degrade-gracefully
  mechanism (`PUT /rules` collision rejection → "Action file error." spoken, D6) already handles
  all five with no new code. Lesson: a documented tradeoff with a "this will need re-measuring"
  caveat should be re-measured with the real checker the moment the next stage makes it
  reachable, not re-estimated from the first stage's numbers — the five collisions here were
  invisible until the real 18-rule set was actually run through `compile_rules`.

- **A self-match check built from a rule's own stated primitives cannot catch an error shared
  between the primitive and the code that accepts it.** `[[BL-B129]]` D6 found `flight.lua`'s real
  `turn_heading` pattern needed the literal word "heading" twice to match at all — once from the
  pattern's own grammar, once more inside the `heading` slot type's own `consume`. `check_rules.py`'s
  self-match step (`generate_samples`/`_expand` → `match_pattern`) never caught this because the bug
  was internally consistent: the slot's own `sample()` lambda baked in the same "needs its own
  'heading' word" assumption the buggy `consume` required, so every generated self-test sample
  matched the buggy grammar it was generated from. A self-match check has no independent oracle for
  "what a human would actually say" — only "is this rule consistent with its own declared
  primitives." Closing this needs a source of realistic utterances outside the rule's own grammar
  (a bench corpus), not a better self-match algorithm.

- **A digit-word homophone fuzzy fallback is unsafe at the matcher's existing character-ratio
  floor, because ordinary rule words sitting next to a numeric slot clear that floor too.**
  `[[BL-B129]]` D3 measured the shared `_WORD_REPAIR_FLOOR` (0.5) against the real vocabulary before
  shipping a general char-ratio fallback for mis-heard numbers: `"degrees"` (the angle slot's own
  name) scores 0.5 against "three", `"down"` 0.57, `"level"`/`"speed"` 0.6, `"flight"` 0.73,
  `"right"` 0.8 — any of these sitting beside a numeric slot would fuzzy-repair into a wrong digit.
  Shipped a small deterministic homophone table instead (to/too→two, for/fore→four, etc.), scoped to
  fire only inside an already-anchored numeric slot's own digit run. General lesson: a fuzzy-repair
  floor tuned for one word class (literals) is not automatically safe to reuse for a different word
  class (digits) without re-measuring it against the words that will actually sit next to the new
  slot.

- **Removing a word from the whisper prompt bias and removing it from the matcher's own tolerance
  are two independent levers, and fixing one does not touch the other.** `[[BL-B129]]` D1 dropped
  "alt" from `rule_words()` (the whisper prompt text) so STT stops being biased toward hearing it —
  but `LiteralElement`'s own fuzzy repair still accepts "alt" as a mis-hearing of "altitude"
  (`_char_ratio("alt", "altitude") == 0.545`, clear of the 0.5 floor), so a heard "alt" still
  matches the rule after the fix. The prompt-bias table and the grammar's own tolerance are
  separate mechanisms that happen to look like the same "do we accept this word" question; a fix
  to one needs its own test, not an assumption that the other moved with it.

- **Filler-word stripping and a word's role as a meaningful token inside an anchored slot can
  conflict, and the fix has to be scoped per call site, not applied globally.** `[[BL-B129]]` D3's
  digit-homophone table maps "to"→"two", but "to" is also an existing filler word stripped from the
  transcript before the rule matcher ever sees it — so "heading to seven zero" lost its "to" before
  `_consume_digit_run` could turn it into a 2. Fixed with an optional `preserve` set on
  `strip_filler`, passed only on the rule-matching path (`frozenset(_DIGIT_WORD_HOMOPHONES) &
  FILLER_WORDS`), leaving the legacy pipeline's own fully-stripped word list untouched. When two
  independent text-normalization passes both claim the same word for different reasons, the fix is
  scoping one pass's effect to the call site that needs the exception, not changing the shared
  table everyone reads.

- **A load-time collision check can disable a rule for a reason that changes nothing at
  runtime, if the runtime merge already resolves ties independently of the registry.**
  `[[BL-17]]`'s rule x legacy collision check disabled a rule whenever its own perturbed sample
  confidently resolved to a different legacy command — but `command_matcher.match_transcript`'s
  rule/legacy merge already picks whichever branch has the higher `match_ratio` once the gap
  clears `SEPARATION_MIN`, regardless of whether the rule exists in the registry at all. So for
  that exact mis-hearing, disabling the rule bought nothing: the mis-hearing still resolved to
  legacy either way, and the only thing lost was correct recognition of the rule's own *clean*
  wording (`cbtm_align`/`cbtm_break`, silently inactive in flight until fixed 2026-11-19,
  `fix/rule-collision-misheard`). Before tightening a load-time gate "to be safe," check what the
  gated outcome actually changes at runtime — a defensive check with no runtime effect only costs
  correctness on the clean case it was never protecting.

- **Fuzzy tolerance divides along closed-set-vs-open-ended, not along slot-vs-literal.** `[[BL-17]]`
  D13 (literal fuzz) plus the Stage 3a review's E12 correction extended near-miss tolerance to a
  rule's *directive* words too ("turn left" / "scan ahead" — the base command plus the handful of
  words that form a short, almost-fixed phrase with it), while a slot's *value* (a number, a
  distance, a landmark) stays exact, never fuzzy-repaired. The dividing line the user drew is not
  "is this a `WordSetElement`/literal vs. a `SlotElement`" (an implementation detail two element
  types happen to have today) but "is this one of a small, closed set of alternatives, or an open,
  arbitrary value" — unit-class words ("armor", "truck") got the same closed-set fuzzy treatment
  for the same reason, as a one-line declared list feeding matching, the STT hint, and the
  readback together. A new slot type inherits exactness by default; fuzziness is opted into only
  when the value really is drawn from a small named set.

- **Punctuation stripped before matching means a literal "." or "," can never reach a rule's own
  grammar, however the pattern spells it.** `vocabulary.normalize_for_match` strips every `.`/`,`
  before any `rule_patterns` slot sees the words, so a plan clause like `<bearing_deg:heading>,
  <distance:distance>` (a literal comma as separator) or a `distance` slot meant to read "3.5"
  literally can never match a real transcript — confirmed by running `match_pattern` directly, not
  assumed. The fix for a genuine decimal is to rewrite a specific digit-dot-digit run back to the
  spoken word "point" *before* the general strip runs, scoped tightly enough not to also rewrite
  this grammar's own pre-existing convention of writing a spoken digit-run back as dotted digits
  ("one eight zero" → "1.8.0") — the "exactly one dot, not chained to another dot on either side"
  qualifier is load-bearing, not cosmetic, and needs its own regression test, not an assumption
  that the general strip and the narrow rewrite don't interact (`[[BL-19]]` Amendment 2 Fix 1).

- **Two adjacent pure-digit slots with no separator word between them cannot both greedily consume
  and reject — the fix is a fixed-width slot that takes only its own width and splices the rest
  back, not a second parsing mechanism.** `heading`'s exact-3-digit grammar and a following
  digit-by-digit `distance` slot, with nothing between them, over-consume into one merged digit run
  and fail outright for every digit grouping Whisper might emit. The shipped fix made the
  fixed-width slot (`heading`) walk the whole contiguous digit run itself, read its own first N
  characters, and splice the remainder back into the match's word list as individual tokens for
  whatever comes next — reusing the existing digit-run-walking mechanism rather than inventing one.
  **That splice then needs its own defensive copy**: `match_pattern_with_ratio` is called
  repeatedly against the *same* shared word-list object (several patterns of one rule, then every
  rule against one transcript), so a slot that mutates its own `words` argument in place leaks a
  splice from one pattern attempt into the next unless the caller copies the list before each
  attempt (`[[BL-19]]` Amendment 2 Fix 2).

- **A word-set alternative can collide with a plain literal naming the same word, invisibly to
  anyone reading either rule by itself.** `[[BL-17]]` multi-pattern's own proof case: adding
  "level off" as a second pattern to `level_off` ("stop turn") collided exactly with the unrelated
  `level_flight` rule's pattern `"level <form:flight|off>"` — its second word-set alternative *is*
  the literal "off," so "level off" resolves at ratio 1.0 against both rules at once. Scanning
  `level_flight`'s own first literal ("level") against other rules' first literals misses this,
  because the collision is hiding inside a word-set's alternatives, not in either rule's visible
  surface form. A hand test-fixture (`test_flight_rules_matching.py`'s own stand-in patterns) can
  also hide this: if the fixture's copy of `level_flight` is written as the plain literal "level
  flight" instead of the real word-set, it never accepts "level off" at all, so the fixture's own
  collision check passes clean while the real shipped rule set collides. The only way to catch
  this class of collision is running the real rule file through the real collision check
  (`tools/check_rules.py` against the live rule set), not reasoning about two rules' literals in
  isolation and not trusting a hand-maintained test fixture to still mirror the shipped grammar.
- **Compare by sound, not spelling, where a closed set of values is expected** (`[[BL-B166]]`,
  2026-12-17). Character ratio against the digit/IRSA words reads spelling: "won" ties two/one,
  "ate" goes to three, "the" to three (0.75), "five" to IRSA mike (0.5 — it once set a wrong snail
  letter), "bearing" to tango (0.5). A crude phonetic key (th→t, igh→ai, eigh→ei, doubled letters
  collapsed) compared against *spoken respellings* ("one"="wan", "eight"="eit") separates them:
  tree/sven/leema/yanky resolve at 0.9–1.0, right/night/bearing/mark stay below 0.75. Three guards
  keep it safe: only where the pattern expects that value type; never the pattern's next word
  (`stop`); never a real number word ("seventy") or a 1–2 letter word. User: *"it's about speech,
  not writing, even though we have to analyse it as text."*
- **Repair state lives where the dialogue lives; the matcher stays stateless.** BL-B166's adapter
  reports, per transcript, a `partial` (what a half-heard command kept and lacks) and every
  `continuation` (each span of a long command the words could fill); body-layer, which knows what
  Petrovich asked for, keeps only a reading that *covers the asked part*. That one filter is what
  stops a bare "five three one" from filling an origin index instead of the snail digits.
- **A gate on untrusted input belongs before every write of the state it guards.** BL-B166's
  faint-reply check first sat only on the "complete → act" branch; the "partial fill → store"
  sibling kept storing faint values until the fix diff was re-read (`.claude/agent-memory/
  reviewer/feedback_gate_every_branch_of_a_merge.md`).
- **`handle_command`'s tail speaks whatever a handler returns** (`[[BL-B168]]`). A handler that
  also `_print`s is spoken twice; a branch that returns early from `handle_command` is never
  spoken (a `_speak_or_defer` readback hands its lines to the tail). A question that must be
  re-armable by "say again" is attached in the tail by a same-dispatch timestamp
  (`PendingTargetChoice.asked_sim`, the `[[BL-B157]]` confirm precedent).
- **Selection is a choice of group, then of unit** (`[[BL-B168]]`). "Nearest" applied to units
  picks the truck in front of the Shilka; ranking groups (IFF, believed danger, nearness) and
  then units inside the winner is what the pilot means by *"default to most dangerous target in
  the group"*.
- **A prompt budget is in tokens, and whisper cuts the front, not the end** (`[[BL-B130]]`,
  2026-12-17). A 200-word guard passed a 197-word, ~237-token prompt silently; whisper kept the
  last 224 tokens and lost the framing sentence and "scan ahead" — the only "scan" in the list.
  Spelling-alphabet words cost 2–3 tokens each, so one rule (`set_mark_snail`) tipped it over.
  The word list is ordered by when a word was first added, so the oldest command words sit at the
  front and are the first to go. Benched on the user's 252 clips: 236 → 240 correct, misses 6 → 3,
  almost all in the scan family. Count with the model's own vocabulary (whisper.cpp tokenizes by
  greedy longest match, no merges) and choose what to drop rather than letting the cut choose.
- **A "sounds like" score built from spelling can disagree with the pilot's ear** (`[[BL-B171]]`,
  2026-12-17). The respelling key heard "develop" as seven/eleven (shared e-v-e-l letters); the
  user hears *twelve*. Compared as a consonant skeleton with voicing folded (d=t, v=f; vowels,
  h, w dropped) it ranks twelve first, 0.57 vs 0.40. And STT writes the "o'" of "o'clock" as the
  article "a" — "develop a clock" is "twelve o'clock", so filler-stripping must not eat it first.
- **Whole-phrase sound matching needs an exactly heard word to anchor it** (`[[BL-B171]]`).
  Unanchored, "fly heading seven zero" scored 0.65 as "scan bearing 270" and "you can" 0.67 as
  "full scan" (a sound-alike anchor "can"/"scan" was still too loose). Numbers are never read from
  the phrase's sound — the digit readers own them — and a phrase-table *example* of a slotted
  command ("report right") is not a template: matched by sound it acts on the bare token.
- **`str.isdigit()` accepts "²"/"①", `int()` does not** — STT text is external input; NFKC in
  `normalize_for_match` folds them before any numeric reader (`[[BL-B171]]` security pass).
- **A small model choosing a command should copy a line, never write one** (`[[BL-B174]]`): the
  brain gets candidate lines (values rendered as heard, unheard ones as `<altitude>`), its reply
  counts only as an exact copy of an offered line, and body acts on that candidate's own token and
  slots — so a value the clip lacked can never appear. Bench: no paraphrase in 36 warm replies;
  it seldom says NONE, so odd clips get odd picks.
- **Garbles most often lose the opening command word**: "heading one two zero" (×4 in December)
  had no candidate while the rule opened with `<verb:turn|fly>`; an unheard *opening* word set now
  gives one line per alternative (`audio-adapter/src/template_pick.py`).
