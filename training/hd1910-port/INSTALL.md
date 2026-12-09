# HD1910 Actuator Port — Install & Preflight

An **actuator/controller port**, not a mass/inertia-calibrated robot and not a
shipped HD1910 walking policy. It adds a Feetech-STS3215-shared-controller BAM
actuator with the identified HD1910 **1910_m6** motor parameters to the
`microduck_local` CPU pipeline, as an opt-in `actuator="hd1910"` path, plus the
train / eval / export identity plumbing. HD1910 is NOT an STS3215 servo — it
reuses the STS3215 *shared BAM controller model* with distinct 1910 parameters.

## What this bundle contains

| File | Description |
|---|---|
| `hd1910_port.patch` | Self-contained diff: 3 NEW files + 5 MODIFIED-file deltas, against lab base `8dad921`. Carries ALL new sources/tests (the lab checkout under `reference/` is gitignored at the build root, so nothing is assumed already present). |
| `1910_m6.json` | Original parameter file, byte-identical to the source (Apache-2.0, LuwuDynamics/xgoduck_rl). |
| `LICENSE_apache2.txt` | Apache-2.0 licence covering the redistributed parameter data and the BAM-derived controller code. |
| `provenance.json` | SHA-256, commit hashes, source URLs, the full frozen profile. |
| `README.md` | What the port is and is NOT (honest scope). |
| `INSTALL.md` | This file. |
| `TEST-REPORT.md` | Final measured test results, reproduction commands and limitations. |
| `SHA256SUMS.txt` | Patch and bundled parameter/license file hashes. |

There are **no loose `.py` payload files** — the patch is the single carrier of
all code. The three new files it creates are:

```
microduck_local/src/microduck_local/robots/hd1910_actuator.py     (NEW)
microduck_local/src/microduck_local/robots/actuator_profile.py    (NEW)
microduck_local/tests/test_hd1910_actuator.py                     (NEW)
```

and the five it modifies in place:

```
microduck_local/src/microduck_local/walk_env.py
microduck_local/src/microduck_local/train.py
microduck_local/src/microduck_local/export_onnx.py
microduck_local/src/microduck_local/eval_onnx.py
microduck_local/src/microduck_local/viz_server.py
```

The patch does **NOT** touch the separately-staged user behavior files
(`behaviors/__init__.py`, `behaviors/core.py`, `behaviors/env.py`,
`train_behavior.py`, `tests/test_behaviors.py`, `tests/test_teach_robots.py`).

## Prerequisites

1. A `microduck-lab` checkout at **exactly** base commit `8dad921`
   (`8dad9218062f7b0ad29ae6d564305411f5a117c2`). The patch's context lines are
   measured against it.
2. `uv sync` completed inside `microduck_local/`.
3. The sibling `microduck_rl/.venv` (BAM @ `62bd8ce`) must exist for the real
   oracle tests. When present, oracle tests EXECUTE and any oracle error FAILS
   the test (it is never hidden as a skip). Only when the sibling venv is
   genuinely absent do the 3 oracle tests skip.

## Preflight — apply WITHOUT touching your index

Do a dry run first, then apply in a throwaway worktree so the preflight never
disturbs your working tree or staged files:

The current workspace already contains the changes; do not apply the patch a
second time. For a separate, unpatched checkout, run from the `microduck-build`
root and freeze an absolute patch path before changing directories:

```bash
PATCH="$PWD/training/hd1910-port/hd1910_port.patch"
cd reference/microduck-lab

git apply --check --whitespace=error "$PATCH"
# Silence means the relevant files match the patch context. Unrelated staged
# behavior files are not touched; edits in the patch's own files can conflict.

WT=$(mktemp -d); rmdir "$WT"
git worktree add --detach "$WT" 8dad9218062f7b0ad29ae6d564305411f5a117c2
git -C "$WT" apply --check --whitespace=error "$PATCH"
git -C "$WT" apply "$PATCH"
git -C "$WT" status --short  # 8 paths; no staged behavior files
# Remove only the throwaway directory created above:
git worktree remove --force "$WT"
```

To apply for real onto your working tree:

```bash
# From microduck-build root, on a separate unpatched checkout:
PATCH="$PWD/training/hd1910-port/hd1910_port.patch"
cd reference/microduck-lab
git apply --check --whitespace=error "$PATCH" && git apply "$PATCH"
```

`git apply` writes to the WORKING TREE only; it does not stage anything, so your
existing index (the 6 staged behavior files) is left exactly as it was.

## Verify

```bash
cd microduck_local

# full HD1910 suite (3 real oracle tests run against the sibling BAM):
uv run --with pytest pytest tests/test_hd1910_actuator.py -q
# -> 101 passed   (2 of which are @slow: a real SB3-checkpoint export+ORT chain
#                 and the live-snapshot stamp; random init, NO long training)

# fast subset only:
uv run --with pytest pytest tests/test_hd1910_actuator.py -q -m "not slow"
# -> 99 passed, 2 deselected

# XL330 / contract non-regression (unchanged behaviour must still pass):
uv run --with pytest pytest tests/test_bam_actuator.py tests/test_export.py \
  tests/test_env_contract.py tests/test_walk_env_physics.py \
  tests/test_robot_spec.py -q -m "not slow"
# -> 70 passed, 1 skipped   (the 1 skip is a platform golden with no recording)
```

Do NOT run the whole `tests/` tree for acceptance: it contains `@slow` real
training in other modules and needs robot assets this port does not touch. Use
the explicit modules above with `-m "not slow"`. A failure OUTSIDE the changed
paths should be reported, not ignored.

## Parameter-file integrity

```bash
# From the microduck-build root (macOS):
shasum -a 256 training/hd1910-port/1910_m6.json
# ef2d51adfb1cc0831b9b02ca19aa9176fceecdf725148d084378d7d9a64afceb
```

The port hard-codes this digest in `actuator_profile.py` and `validate_profile`
refuses any stored profile whose `params_sha256` does not match it.

## Supported entry points

| Command | Status |
|---|---|
| `train-walk --actuator hd1910` | ✅ Supported (duck body only). Writes the FULL validated profile to `run.json`. |
| `train-walk --actuator hd1910 --init-from <hd1910-run>` | ✅ Supported — only when the donor carries the SAME complete validated profile. |
| `train-walk --actuator hd1910 --init-from <xl330/no-profile run>` | ❌ Rejected BEFORE any worker is forked (mismatch guard). |
| `train-walk --init-from <hd1910-run>` (no `--actuator`) | ❌ Rejected (XL330 run can't resume an HD1910 donor). |
| `export-walk <hd1910-run>` | ✅ Stamps the run's full `bam_actuator_profile` into the ONNX; a malformed/missing profile FAILS the export. |
| `eval-walk <hd1910-policy.onnx>` | ✅ Auto-detects HD1910 from the ONNX stamp and reconstructs the trained `action_delay`. |
| `eval-walk <hd1910-policy.onnx> --actuator bam` | ❌ Rejected (identity conflict). |
| `eval-walk <unstamped.onnx> --actuator hd1910` | ❌ Rejected (file never recorded HD identity). |
| lab/viewer preview of a standalone HD1910 `policy.onnx` | ✅ Routed: `env_kwargs_for_policy_path` reads the ONNX stamp and sets `actuator_force=hd1910`; a corrupt HD stamp is REFUSED from the stage. |

## Unsupported / out-of-scope (explicit, not silent)

- **XL330 strength-ladder curricula / `train-behavior` XML→BAM teachers.** HD1910
  rejects `bam_current_scale != 1` and `MICRODUCK_BAM_VIN` (the STS3215 model has
  no firmware current limiter to scale). Those auto-distill / strength-ladder
  recipes are NOT supported as an HD1910 training workflow. The strength-scale
  and voltage-override guards reject their unsupported settings, but this does
  not prove every legacy recipe/teacher combination is blocked. Do not use
  `train-behavior` or the Teach UI for HD1910 until those task-specific paths are
  adapted and tested.
- **Non-duck bodies.** `actuator="hd1910"` raises for G1 / Asimov / MARS — those
  have their own motor models.
- **Full sim2real fidelity.** This validates the STS3215 control law + training
  config and the m6 friction/motor parameters against the real BAM oracle. The
  full HD1910 body mass/inertia/geometry, the velocity moving-average window, and
  the kp/kd DR ranges are NOT independently calibrated for the 1910 — see
  `validation_scope`/`not_yet_validated` in the stamped profile. There is no
  shipped, learned HD1910 walking policy here.
- **Browser UI.** The port routes the HD1910 profile through the common policy
  loader (`env_kwargs_for_policy_path`) and the eval/export resolvers; it does
  NOT add any HD1910 browser UI, and no claim is made that the web front-end
  reads the metadata.

## Environment variables

| Variable | Effect on the HD1910 path |
|---|---|
| `MICRODUCK_ACTUATOR=hd1910` | Selects HD1910 as the env default (resolved exactly as walk_env does: `actuator_force` > `MICRODUCK_ACTUATOR` > `actuator`). |
| `MICRODUCK_BAM_VIN=<v>` | **REJECTED for an HD1910 run/profile.** The frozen supported profile samples battery voltage per-env from `vin_range=(7.4, 8.0)`; a pinned vin is not the supported config, so `build_hd1910_profile` raises rather than recording a profile that misdescribes the run. (The low-level `BamHD1910Actuator` constructor still validates it in `[6.0, 9.0]` for diagnostic use, but that is not the recorded train-walk profile.) |
| `MICRODUCK_BAM_CURRENT_SCALE=<s>` | **REJECTED when != 1** for HD1910. |
