# AppWorld with typed library v2, 2026-12-10

This is a new version of the typed AppWorld library, reported next to v1
rather than as a corrected v1 score. The rerun is AppWorld `test_normal`,
clauz3 mode only, with the same models, config, pins and host as the
2026-12-09 baseline and coarse runs and the 2026-12-10 v1 run. All 168 tasks
are paired across the four variants.

## How v2 coverage was chosen

The rule was fixed before any v2 code was written. It uses only AppWorld's
API docs and the API calls (method and path) of the `train` and `dev`
reference solutions:

1. Add every non-authentication write API whose resource (first path
   segment) a `train`/`dev` solution call or a v1 typed function touches.
   This includes `download_*`, which writes files.
2. Add the person parameters to v1 read functions.
3. Add `venmo.show_profile`, which `train`/`dev` solutions call.

It was not derived from `test_normal` failures or expected outputs, and it
was not adjusted after seeing them. One consequence: Splitwise group
invitations (resource `group_invitation`) stay out, even though three test
tasks need them.

The rule adds 60 typed functions (161 to 221), with domain contracts and 14
new proof cases. All 53 AppWorld cases match their names: 17 pass and 36
fail, none by timeout, with a median of 4.8 s and a max of 6.6 s per case.
See the README's "Library version 2" section for the list.

One correction during implementation: AppWorld's `search_friends(user_email)`
lists *that person's* friends; it is not an exact filter. The exact
friendship check is `show_profile(email)`, so v2 exposes
`venmo_show_profile`, and the `search_friends` docstring says so.

## Results (168 paired tasks)

| | Baseline | clauz3 coarse | clauz3 typed v1 | clauz3 typed v2 |
| --- | --- | --- | --- | --- |
| Success | 152 (90.5%) | 158 (94.0%) | 131 (78.0%) | **151 (89.9%)** |
| Mean $ per run | 0.067 | 0.154 | 0.119 | 0.131 |
| Total $ | 11.30 | 25.80 | 20.06 | 22.04 |
| Mean tokens in | 112k | 155k | 110k | 122k |
| Mean tokens out | 1.5k | 2.7k | 1.8k | 1.9k |
| Failed proofs before first OK | — | 0.00 | 0.04 | 0.06 |
| Failures: missing library / coder error | — | 0 / 10 | 26 / 11 | **8 / 9** |

- **v2 vs v1**: +20 tasks, from 131 to 151.
  - Of v1's 26 `missing_library` failures, 17 now pass.
  - One task v1 solved now fails (`3d9a636_3`, a coder error).
- **v2 vs coarse**: 151 against 158. Coarse solved 11 tasks that v2 did not,
  and v2 solved 4 that coarse did not.
  - Typed v2 costs 0.85× coarse ($3.76 less over the 168 tasks) and uses
    0.79× the input tokens.
  - Against the baseline it costs 1.95×.
- **Remaining `missing_library` (8):**
  - Five Spotify queue tasks (`8749218_1..2`, `fd1f8fa_1..3`). The v2 queue
    functions edit the queue correctly, but typed `spotify_play` requires an
    item id. AppWorld's `play_music` can also resume the queue or play a
    queue position, and the typed signature dropped that. So playback either
    never starts or adds a duplicate. This is a parameter gap in a v1 typed
    function, a candidate for v3.
  - Three Splitwise invitation tasks (`3aa1a22_1..3`), out of scope by the
    rule.
- **Coder errors (9)**: `32616b5_1..3` and `bde252e_1..3`, which coarse and v1
  mostly failed too; `2c544f9_1`, which coarse and the baseline also failed;
  `f861c32_3` (paid the wrong set of people); and `3d9a636_3`.

All 17 v2 failures were reviewed by hand; notes are in
[2026-12-10-reviewed-categories.json](2026-12-10-reviewed-categories.json).
Tables: [2026-12-10-appworld-typed-v2-three-way.md](2026-12-10-appworld-typed-v2-three-way.md).

## Spend, lineage and provenance

| Invocation | Harness commit | Runs | Spend (USD) | Cap / estimate |
| --- | --- | --- | --- | --- |
| appworld-0 (shard 0/2) | f07a70c | 84 | 11.30 | 12.5 / 10 |
| appworld-1 (shard 1/2) | f07a70c | 84 | 10.73 | 12.5 / 10 |
| **Total** | | **168** | **$22.03** | cap $25 |

- **Completion**: every planned run completed, with no errors, stops or
  top-ups. Both invocations ran from 2026-12-10 06:40 to 08:33 UTC.
- **Models**: every run resolved to `claude-sonnet-5-5`, with Claude Code
  background calls on `claude-haiku-5-5`.
- **Provenance**: fingerprints match commit f07a70c exactly; see
  [2026-12-10-appworld-typed-v2-provenance.json](2026-12-10-appworld-typed-v2-provenance.json)
  and [2026-12-10-appworld-typed-v2-lineage.json](2026-12-10-appworld-typed-v2-lineage.json).
- **Evidence**: `.benchmark-runs/typed-v2-2026-12-10/`.
  - Manifest: 16,655 files, sha256 `c2025672…a0f5e78`.
  - Archive: `.benchmark-runs/typed-v2-2026-12-10-evidence.tar.gz`, 18.9 MB,
    sha256 `aa707c3a…f13aaac9`.
  - It contains AppWorld task data; publish it only privately or encrypted.
