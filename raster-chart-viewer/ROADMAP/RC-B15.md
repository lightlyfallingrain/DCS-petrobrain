# RC-B15 — A fit-upload test assumes a case-sensitive filesystem

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

- [x] **RC-B15 — `tests/test_server.py::test_put_fit_gate_not_passed_is_409_and_not_written` fails
  on a case-insensitive filesystem.** #status/done
  Found 2026-12-16 running the viewer's suite on macOS for [[MI-B12]] (`plans/mi-b12-labels/review.md`,
  review 2). The test asserts `fits/Syria-32m.json` does not exist while its own fixture wrote
  `fits/syria-32m.json`; on macOS (APFS) the two names are the same file, so the assertion can never
  hold — checked directly: `Path("…/Syria-32m.json").exists()` is `True` when only the lowercase file
  exists. Windows' NTFS is case-insensitive too, so it likely fails there as well (unverified); it
  passes only on a case-sensitive filesystem such as WSL's own ext4.

  It also raises a real question the test was written to guard: whether the PUT route's
  `<Terrain>-<tier>.json` and the fixture's `<terrain>-<tier>.json` can ever be two different files
  on the machines the viewer runs on. Fix the test (or the naming) once that is decided.

  **Fixed 2026-12-16** (`fix/rc-b15-fit-test-case`). The naming question settles itself: the server
  reads fits by their contents, never their filename (`chartfit.load_fits_dir`), and every committed
  fit already uses the PUT route's `<Terrain>-<tier>.json`. So the lowercase name existed only in the
  test fixture. `_write_syria_32m_fit` now writes `Syria-32m.json`, the same file a PUT would write;
  the 409 test checks that file still holds the fixture fit and that no other file appeared, which
  holds on any filesystem. No server change. Suite passes on macOS.
