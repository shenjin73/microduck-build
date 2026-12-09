# HD1910 Actuator Port — Delivery Bundle

**Ported:** the Feetech-STS3215 *shared BAM controller* driving the identified
HD1910 **1910_m6** motor parameters, into the `microduck_local` local CPU
training harness as an opt-in `actuator="hd1910"` path — plus the train / eval /
export / viewer **identity plumbing** that keeps an HD1910 policy from being run
as an XL330 one.

This is an **actuator/controller port**. It is **NOT**:
- a mass/inertia/geometry-calibrated HD1910 robot (the body physics are the
  Microduck's; only the actuator model is the 1910's);
- an HD-ready learned walking policy (there is no shipped, trained HD1910 gait
  here);
- a claim that the HD1910 is an STS3215 servo. The 1910 reuses the STS3215
  *shared BAM controller implementation* (JSON `actuator="sts3215"`) with its
  own distinct, system-identified motor parameters.

**Licence:** port/controller code Apache-2.0; parameter data redistributed from
LuwuDynamics/xgoduck_rl (Apache-2.0, see `LICENSE_apache2.txt`).

See `INSTALL.md` for the patch, preflight, exact test commands, and the
supported/unsupported entry-point table.

---

## What was done

An opt-in `actuator="hd1910"` path in `microduck_local`, modelled on the
existing XL330 BAM port, plus a dependency-light **actuator-profile** module
that gives an HD1910 run a verifiable identity across train → export → eval →
viewer.

### Files added / changed (all carried by `hd1910_port.patch`)

| File | Change |
|------|--------|
| `robots/hd1910_actuator.py` | **NEW** — `BamHD1910Actuator`, `DelayBuffer`, `hd1910_actuator_profile()` |
| `robots/actuator_profile.py` | **NEW** — dependency-light helper (no torch/SB3; imports NumPy and optional MuJoCo through the actuator constants): `resolve_effective_actuator`, `build_hd1910_profile`, `validate_profile`, `validate_request_env`, `profiles_match`, `PROFILE_VERSION` |
| `walk_env.py` | `actuator="hd1910"` branch, stored in the shared `self.bam` seam; duck-body guard; `bam_current_scale` rejection; shared-model refusal |
| `train.py` | `--actuator hd1910`; resume mismatch guard BEFORE `make_vec_env`, resolving the effective actuator through the helper (so `--actuator hd1910` in `actuator_force` is seen); full validated profile stored in `run.json['bam_profile']` |
| `export_onnx.py` | `_stamp_hd1910_profile_if_needed` retrieves + re-validates the run's stored profile and stamps it into both the final ONNX and the live snapshot; malformed/missing HD profile FAILS the export |
| `eval_onnx.py` | `resolve_eval_actuator`: strict ONNX-stamp read, sidecar/ambient-env/flag conflict rejection, unprofiled-explicit-HD rejection, auto-select + trained `action_delay` reconstruction |
| `viz_server.py` | `env_kwargs_for_policy_path` routes an HD1910 ONNX stamp into the common preview loader; `_make_env` keeps HD1910 on a private model (like `bam`) |
| `tests/test_hd1910_actuator.py` | **NEW** — 101 tests (3 REAL BAM-oracle, unit, integration, guard, resolver, viewer, 2 `@slow` end-to-end) |

### Architecture

`BamHD1910Actuator` lives in `self.bam` (the SAME field as `BamXL330Actuator`),
so every `env.bam is not None` caller works. `self.bam_profile = "hd1910"` (vs
`"xl330"`) distinguishes them. The existing XL330/xml defaults are retained and their regression tests pass.
A platform-specific golden without a local recording is skipped; this is not
proof of identical numerical results on every platform.

Sharing `self.bam` fixes the pipeline hooks only. It does NOT make every task
adapter work — see unsupported paths below.

---

## Parameter provenance

| Item | Source | SHA / Commit |
|------|--------|-------------|
| Motor parameters (kt, R, armature, friction…) | `LuwuDynamics/xgoduck_rl` `…/robot/xgoduck/params/1910_m6.json` | commit `326d77a1122870bdefa2c36403937502c958e69c` |
| JSON SHA-256 | file hash (replica + kissqy forks byte-identical) | `ef2d51adfb1cc0831b9b02ca19aa9176fceecdf725148d084378d7d9a64afceb` |
| Shared controller law (error_gain=0.166, max_pwm=0.97, no current limiter) | `better-actuator-models` `bam/feetech/actuator.py` | installed commit `62bd8ce12154340be97e06f7f41a0ca8f116d967` |
| kp_fw=5.0, vin_range=(7.4, 8.0), vin_drop/vin_min, delay bounds | microduck-replica `robot/hd1910/README.md` and HD1910 robot/task configuration | — |
| `_goal_reset_pending` reset seeding | microduck-replica `actuator/feetech_bam.py` | commit `25791f0bd260fd869ed841578785fa8d7e14396d` |

---

## Shared-controller differences from XL330

1. **No firmware current limiter** — the BAM *model* has no `max_current` clamp
   (XL330's port adds a 1.75 A firmware limit). This is a statement about the
   model, not a claim the physical servo has no protections.
2. **Rate-limited target** — `q_target_smooth = clamp(q_target, smooth ± max_vel·dt)` before the P-controller.
3. **error_gain = 0.166** — oscilloscope-measured on a physical STS3215.
4. **max_pwm = 0.97** (XL330: 1.0).
5. **kp_fw = 5.0** training override (shared controller default is 32).
6. **`_goal_reset_pending`** — seeds `q_target_smooth` from actual `qpos` on the first compute after each reset.
7. **force_limit** — `max(vin_range)·kt/R` = 8.0·kt/R = **1.0163 Nm** when a range is given (matches `BamActuator.edit_spec`); 7.4·kt/R = 0.9401 Nm ONLY for the `vin_range=None` constructor case. `armature` is **apparent reflected inertia** (system-ID), not bare rotor inertia.

---

## Identity guards

- **Profile helper (`actuator_profile.py`)** — one frozen supported profile
  (`profile_version=2`), carrying the parameter SHA-256, the BAM commit, the
  controller constants, and the effective config (`vin_range`,
  `vin_drop_gain_range`, `vin_min`, `action_delay` + consistent delay bounds).
  `validate_profile` is strict: it rejects a non-dict, missing keys, a wrong
  name/version/digest, non-finite or bool-as-number constants, tampered ranges,
  a non-bool `action_delay`, or delay bounds inconsistent with it. Stored-profile
  validation is independent of the current process env; a SEPARATE
  `validate_request_env` rejects a live `MICRODUCK_BAM_VIN` / `current_scale`.
- **Resume guard (train.py)** — runs BEFORE `make_vec_env`. XL330↔HD1910 in
  either direction, and a historical no-profile donor as an HD1910 donor, raise
  `SystemExit`. HD1910→HD1910 requires the donor to carry the SAME complete
  validated profile.
- **`run.json['bam_profile']`** — the FULL validated profile dict for HD1910
  runs (not just a name), else `null`.
- **ONNX stamp** — `bam_actuator_profile` written on the final export AND the
  live snapshot; a malformed/missing HD profile FAILS rather than dropping.
- **eval resolver** — strict stamp read (no silent swallow), conflict rejection
  vs `--actuator`, ambient `MICRODUCK_ACTUATOR`, and a disagreeing sidecar;
  explicit `--actuator hd1910` on an unprofiled file is refused.
- **viewer** — the common policy loader routes an HD1910 stamp into
  `actuator_force=hd1910`; a corrupt HD stamp is refused from the stage. No
  browser-UI claim is made.
- **Body guard** — HD1910 refused for non-duck bodies; **current-scale guard** —
  `bam_current_scale != 1` refused.

---

## Validation scope (honest)

Validated: the shared BAM control law and the 1910_m6 motor/friction parameters,
against the REAL sibling BAM oracle (`BamActuator._compute_friction_budget` and
`STS3215Actuator.compute_control`/`compute_torque` at commit `62bd8ce`).

NOT independently calibrated (recorded in the profile as
`not_yet_validated = "full_hd1910_mass_inertia_geometry"`): the HD1910 body
mass/inertia/geometry, the velocity moving-average window, and the kp/kd DR
ranges. This bundle does not ship a learned HD1910 gait and nothing here has run
on HD1910 hardware.

---

## Test results (exact)

```
# from microduck_local/
uv run --with pytest pytest tests/test_hd1910_actuator.py -q
#   -> 101 passed    (3 REAL oracle tests execute against microduck_rl/.venv @ 62bd8ce;
#                    2 @slow: SB3 checkpoint->export->ORT and live-snapshot stamp)

uv run --with pytest pytest tests/test_hd1910_actuator.py -q -m "not slow"
#   -> 99 passed, 2 deselected

uv run --with pytest pytest tests/test_bam_actuator.py tests/test_export.py \
  tests/test_env_contract.py tests/test_walk_env_physics.py \
  tests/test_robot_spec.py -q -m "not slow"
#   -> 70 passed, 1 skipped   (XL330 / contract non-regression; the skip is a
#                              platform golden with no local recording)
```

Final broader regression: **301 passed, 9 skipped** across BAM/performance parity,
export, env contract/physics, robot specs, G1 pipeline, behaviors, Teach and policy
composition (`-m "not slow"`). See [TEST-REPORT.md](TEST-REPORT.md) for exact commands,
verification scope and warnings.

Scope: explicit modules + `-m "not slow"`. The full `tests/` tree is NOT part of
acceptance (it has unrelated `@slow` training and robot-asset downloads).

## Current checkout usage

This workspace's `reference/microduck-lab` already has the port applied; do not
apply the patch a second time. For another checkout use [INSTALL.md](INSTALL.md).

```bash
cd reference/microduck-lab/microduck_local
# Explicit HD1910 selection; this starts training, so set the budget deliberately.
uv run train-walk --actuator hd1910 --envs 4 --steps 4096 \
  --run-name hd1910-smoke
# Export after it completes:
uv run export-walk runs/hd1910-smoke
uv run eval-walk runs/hd1910-smoke/policy.onnx
```

The short budget is a pipeline check, not a learned walking policy. It has not
been launched as a standalone training job in this implementation session.
Existing custom Teach recipes/XL330 teachers need separate HD1910 integration;
do not select them as an HD1910 training route merely by setting an environment
variable.
