### Review Summary

Reviewed `feature/mi-brief-page-fixes` at tip `aec52956f69e99fe59dbe384b8e87d68f8a67583`
(base `eb8d7752`) — one commit past the task's stated tip `bef40197`; the extra commit
(`aec52956`) is docs-only (records the user's choice C on the own-flight-pairing open question,
no source change), so the code reviewed below is unaffected and unchanged from `bef40197`.
Video game add-on (DCS World).

Checked against `docs/acceptance/2026-12-08-brief-page-feedback.md` (plus the "what they do"
amendment and the later "choice C" note) and `plans/mi-brief-page-fixes/implementation.md`.
All nine numbered feedback items verified against the diff and, where practical, against the
real stored mission's rendered output quoted in the implementation log.

Particular scrutiny:

- **ATGM pairing (`total_round_count`)**: halving is scoped to Shturm/Ataka by a `"- ATGM,"`
  marker plus family-name substring match on the *generated long name*, not a CLSID hand list —
  matches the task's "derive from data" instruction. Verified against the real mission's own
  CLSIDs: `{B919B0F4...}` (4 pylons → 2 hardpoints × 2 = 4) and `{6A4B9E69...}` (2 pylons × 20 =
  40), both reproduced exactly in the implementation log and in `test_total_round_count_*`.
  One real edge found: `{CHAP_8x9M120_Ataka_V}` ("8 x Ataka 9M120 - ATGM, ...") also matches the
  family-name substring, and if it were ever an *ownship* loadout CLSID the `// 2` halving would
  be wrong for it (it's a different physical rack, not the Mi-24P's two-pylon-per-hardpoint
  block). Traced the call site: `loadout` only ever comes from `BriefingFacts.loadout`, which
  `_build_loadout` builds from `ownship_group` alone (`briefing_facts.py:304`) — never from an
  allied flight — and this project's scope is Mi-24P-only ownship, so the CHAP CLSID can't reach
  this code today. Noted as a scoping fragility (the function doesn't itself know it's ownship-
  only; that invariant lives one layer up), not a live defect — see Optional Refinements.
  For Mi-8MT/other non-ATGM launchers: no pairing rule applies (`_is_paired_atgm` only matches
  the two named families), so counts multiply by raw pylon count as before — correct, and also
  moot in practice since ownship is always Mi-24P.
- **Comms split / "what they do" amendment**: `_split_comms` + `_match_flight_line` match by
  callsign token first, fall back to unambiguous type+count among unmatched *relevant* rows,
  and leave genuinely ambiguous lines as notes under the table — never guesses. Verified against
  the real mission's own callsign discrepancy (text "255" vs. editor "111") via
  `test_comms_text_named_contact_matched_by_type_and_count_when_callsign_disagrees`. The matched
  role overwrites the row's bare editor task label per the amendment's own wording ("bring that
  into the table"); unmatched flights keep their editor label. Own-flight self-description is
  dropped or folded into `flight.note`, tested both ways.
- **"File over prose"**: the channel/radio tag attached to a comms line (`_comms_item`) is always
  resolved from the mission file's own radio-preset table (`channels_for_frequency`), never from
  the model's narrative text; the model's prose is used only for line text and, via
  `_role_text`, the "what they do" phrase — never for a fact code could derive itself (frequency,
  channel, count, callsign). Consistent with the project's standing rule and the predecessor
  plan's required fix.
- **Old stored readings**: `mission_name` is a new `BriefingFacts` field; a pre-existing
  `understanding.json` has no such key, `facts.get("mission_name")` degrades to `None`, and the
  page falls back to the literal "Mission" subtitle rather than erroring or showing the hash —
  confirmed by the implementation log's own render of the real stored mission.
- **Own-flight fold**: reuses `filter.relevance.named_in_order` (now public), correctly covers
  both `Follow` and `Escort`, in either direction. Confirmed it does not fire on the real CSAR
  mission (no structural order exists; "wingman to 218" is model prose, not a `.miz` fact) — this
  was flagged by the implementer as a deviation from the acceptance doc's assumption, and the
  later `aec52956` commit records the user's explicit choice (C: leave to pilot editing, no
  further fix) — resolved, not outstanding.
- Graph query (`gq.sh`) run on file-over-prose/comms-split topic to check for an existing
  documented convention being overridden; nothing found beyond what's already cited inline in
  the diff's own comments (`plans/mi-brief-prose/plan.md`'s review-stages4-6.md).

### Required Fixes

None.

### Optional Refinements

- `total_round_count`'s `_is_paired_atgm` matches by family-name substring across *any* CLSID in
  the generated weapon table, not scoped to "launcher shapes that occupy two Mi-24P pylons per
  hardpoint." It is correct today only because the one call site (`_loadout`) is reachable
  exclusively from ownship's own ("always Mi-24P") ground truth. If a future change ever lets
  this formatter run over a non-Mi-24P loadout (an allied flight's loadout column, a different
  airframe), `{CHAP_8x9M120_Ataka_V}`-shaped multi-round-per-pylon Ataka racks would be wrongly
  halved. Worth a one-line comment at the `_is_paired_atgm`/`total_round_count` call site noting
  the "ownship-only" assumption it currently relies on, so the next person extending this
  function sees the dependency rather than rediscovering it. Not a fix now — there is no such
  call site yet.
- `_radio_presets_cockpit` (new) and the pre-existing `channels_for_frequency` both read a
  frequency value out of the mission file's own radio-preset JSON with only an
  `isinstance(frequency, (int, float))` guard, no `math.isfinite()` check — unlike every sibling
  float-parse in this same module tree (`briefing_facts.py`, `territory.py`, `miz/reader.py`,
  `filter/relevance.py`), which all apply `math.isfinite` per the standing "every float parsed
  from outside the process" rule. The new function mirrors the pre-existing gap rather than
  introducing a new one, and the practical risk is minimal (a hand-edited or corrupted `.miz`
  radio table), but it is the one float-parse in this feature's new code that doesn't match the
  project's own convention. Worth closing opportunistically, not blocking this review.
- Assumption 4 in the acceptance doc ("code adds radio and channel once; the model's text no
  longer repeats them") names a change to the model's own prompt/output shape that this diff does
  not make — no `synth`/prompt file is touched. None of the nine numbered user items require it,
  so it's correctly out of scope here, but it's worth carrying forward explicitly (e.g. into
  `mission-interpreter`'s backlog) rather than letting it quietly drop, since the acceptance doc
  states it as a found discrepancy.

### Verdict
APPROVED

### Review Confidence
Full read of the diff (`git diff eb8d7752..HEAD`), the implementation log, and the acceptance
doc including its later amendment and the `aec52956` "choice C" note. Ran
`ruff format --check`, `ruff check`, `mypy src` (strict, clean on 48 files), and
`fast-tests.sh mission-interpreter` (172 passed, 2 skipped) from this worktree. Did not re-run
the full `pytest -q` suite (DoD's job, already reported in the implementation log at 339
passed/5 skipped) or re-render the real stored mission myself — relied on the implementation
log's own rendered output, cross-checked against the test assertions for the same figures.
