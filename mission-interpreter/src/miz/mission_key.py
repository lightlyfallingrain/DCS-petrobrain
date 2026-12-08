"""The reuse key (U1, `plans/bl15-mission-start/plan-stage2.md`): a
SHA-256 over the uncompressed `mission`, `l10n/DEFAULT/dictionary`, then
`l10n/DEFAULT/mapResource` zip entries of a `.miz` file, in that fixed
order. Unchanged mission -> same key wherever the file lives (DCS flies a
temp copy at every start, whose own timestamp changes every start -- see
the plan's "The reuse key (U1)" section); any ME save that changes one of
these three entries -> a new key.

**The collector (aircraft-layer, Stage 4) computes the identical hash
independently**, from the raw bytes it already has, rather than importing
this module (module independence -- every subproject carries its own few
lines). Both sides' tests assert against **one committed expected hex
value** for the synthetic fixture, copied verbatim into each test file --
see `tests/test_miz_mission_key.py` -- so a drift in either
implementation fails both, not just one.

`l10n/DEFAULT/mapResource` is optional -- not every mission carries one
(no briefing/kneeboard image map); its absence contributes nothing to the
hash at all (not even an empty placeholder), so a mission with no map
resource entry hashes the same whether or not an empty member existed.

**No runtime caller in this subproject** (plan, "Amended 2026-12-04,
later the same day," Stage 0's probe results): the collector hashes the
*original* mission file's tables for the key it names in `/mission_start/
latest`, while the MI service's `PUT /missions/{key}` always receives
DCS's re-serialised *temp copy* -- the two inputs legitimately produce
different hashes even for an unchanged mission, so `service/server.py`
cannot call this function to verify the key it is given; it trusts the
key named in the URL instead. This module stays only for
`tests/test_miz_mission_key.py`'s collector-parity check (the pinned hex
value both sides' tests must agree on) and as a utility the collector's
own Stage 4 implementation mirrors in kind."""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path
from typing import IO

#: Fixed order -- the hash is over these three entries' uncompressed bytes,
#: concatenated in this order, any entry missing from the archive simply
#: skipped (see module docstring on `mapResource`).
_MISSION_MEMBER = "mission"
_DICTIONARY_MEMBER = "l10n/DEFAULT/dictionary"
_MAP_RESOURCE_MEMBER = "l10n/DEFAULT/mapResource"

_HASH_MEMBERS = (_MISSION_MEMBER, _DICTIONARY_MEMBER, _MAP_RESOURCE_MEMBER)

#: Decompressed-size cap for one of `_HASH_MEMBERS` -- [[MI-B5]], lowest
#: priority site (this module has no runtime caller, see module
#: docstring). Mirrors `miz.reader.MAX_LUA_MEMBER_BYTES` (same three Lua
#: members, same measurement); no shared import across this module and
#: `reader.py` on purpose -- this one is test-only scaffolding, not part
#: of the read path a mission actually flows through.
MAX_MIZ_MEMBER_BYTES = 32 * 1024 * 1024  # 32 MB


def _read_capped(archive: zipfile.ZipFile, name: str, cap: int) -> bytes:
    """Read zip member `name`, raising `zipfile.BadZipFile` if its
    declared or actual decompressed size exceeds `cap` bytes.

    A pre-read check against `ZipInfo.file_size` alone is not sufficient
    -- a crafted header can understate a member's real size, and
    `ZipFile.read(name)` (an unbounded read) decompresses through to the
    real end of the stream regardless of what the header claims
    (confirmed live, mirrors `reader.read_capped_zip_member`'s own
    docstring and `plans/miz-read-guards/implementation.md`'s
    "ZipExtFile" finding). Reading through `ZipFile.open(name)` capped to
    `cap + 1` bytes bounds memory to roughly `cap` regardless of a lying
    header, since the underlying zlib decompressor is given
    `max_length=cap + 1` on every call."""
    info = archive.getinfo(name)
    if info.file_size > cap:
        raise zipfile.BadZipFile(
            f"zip member {name!r} declares {info.file_size} bytes, over the "
            f"{cap}-byte cap"
        )
    with archive.open(name) as handle:
        data = handle.read(cap + 1)
    if len(data) > cap:
        raise zipfile.BadZipFile(
            f"zip member {name!r} is over the {cap}-byte cap (read exceeded it)"
        )
    return data


def mission_key(miz_path: str | Path | IO[bytes]) -> str:
    """64-character lowercase hex SHA-256 over the uncompressed bytes of
    `_HASH_MEMBERS`, read directly from the zip at `miz_path` -- deliberately
    independent of `miz.reader.read_miz`'s parse (a byte-identical re-zip of
    the same Lua text must hash identically, and this must not depend on
    whether the mission parses cleanly at all). `miz_path` may be an
    already-open binary stream (`zipfile.ZipFile` accepts one directly) --
    exercised by this module's own tests over bytes already in memory; see
    the module docstring for why nothing in this subproject calls this at
    runtime any more."""
    digest = hashlib.sha256()
    with zipfile.ZipFile(miz_path) as archive:
        names = set(archive.namelist())
        for member in _HASH_MEMBERS:
            if member not in names:
                continue
            digest.update(_read_capped(archive, member, MAX_MIZ_MEMBER_BYTES))
    return digest.hexdigest()
