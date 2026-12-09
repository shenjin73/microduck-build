# HD1910 CPU port — final verification

## Delivery status

The current local `reference/microduck-lab/microduck_local` checkout contains an
opt-in HD1910 actuator path. The tracked delivery is `hd1910_port.patch`, against
lab commit `8dad9218062f7b0ad29ae6d564305411f5a117c2`. It contains five modified
source files, two new source modules, and one new test module. The existing
staged behavior changes and unrelated working files were left untouched.

No Git commit or push was performed for this port.

## Final measured tests

Run the following from `reference/microduck-lab/microduck_local`:

```bash
uv run --offline --with pytest pytest tests/test_hd1910_actuator.py \
  -q -p no:cacheprovider
```

**101 passed, 0 skipped**, 32.77 seconds in the final local run. This includes
three actual BAM-reference comparisons and two explicitly marked short
integration tests. The oracle uses the installed sibling `microduck_rl/.venv`
BAM package; its `direct_url.json` records commit
`62bd8ce12154340be97e06f7f41a0ca8f116d967`. Oracle subprocess failures fail the
tests; they are not converted into skips when the reference is available.

Covered areas:

- P gain conversion, target-rate limiting, PWM saturation and back-EMF against
  the actual Feetech BAM controller, using identified HD1910 motor parameters;
- the M6 friction budget against `BamActuator._compute_friction_budget`, rather
  than a copied equation used as its own reference;
- reset/target-history handling, bus-lag bounds, applied-force publication,
  voltage sag, finite values and MuJoCo model preparation;
- explicit actuator selection and non-duck/current-strength rejection;
- strict profile validation, including nonfinite numbers, parameter/source
  identity, ranges and consistent delay settings;
- actual `train.main` mismatch checks before worker creation and output-file
  mutation, historical donor identity independent of ambient overrides;
- actual eval resolver behavior for standalone ONNX, conflicting CLI/env
  selections, missing/empty/duplicate/corrupt metadata and stale sidecars;
- ordinary server errors for invalid policy identity, rather than propagating
  CLI `SystemExit` through a long-running server;
- a very short SB3 training/checkpoint → normalized ONNX export → ONNX Runtime
  inference → eval/profile-resolution test, plus live-export stamping tests.

The short integration weights are test artifacts, not a learned or deployable
walking policy. These tests do not establish a long training job's convergence,
standing/stepping stability or production-browser end-to-end behavior.

Broader existing regression command:

```bash
uv run --offline --with pytest pytest \
  tests/test_bam_actuator.py tests/test_bam_perf_parity.py \
  tests/test_export.py tests/test_env_contract.py \
  tests/test_walk_env_physics.py tests/test_robot_spec.py \
  tests/test_g1_pipeline.py tests/test_behaviors.py \
  tests/test_teach_robots.py tests/test_compose_policy.py \
  -q -m 'not slow' -p no:cacheprovider
```

**301 passed, 9 skipped**, 10.43 seconds in the final local run. Skips remain
reported, including reference/platform-dependent cases; no skipped test is
claimed as passing. The full unrelated robot/training test tree was not an
acceptance requirement. Earlier executor attempts at the whole tree are not
presented as a full-suite pass.

Warnings: existing AnyIO/pytest API deprecation and the pinned legacy PyTorch
ONNX exporter deprecation. The environment/lockfiles were not modified to remove
these warnings.

## Patch and source verification

The final patch was checked and applied in a temporary isolated Git fixture
containing the exact five original source files from the base SHA. All eight
resulting source/test files matched the current edited files byte-for-byte.
`git apply --check --whitespace=error` passed. The fixture was removed afterward.
The original lab's staged binary diff was identical before/after this check.

The bundled parameter JSON's SHA-256 is
`ef2d51adfb1cc0831b9b02ca19aa9176fceecdf725148d084378d7d9a64afceb`, matching the
recorded LuwuDynamics source. See `SHA256SUMS.txt` for the final patch and license
hashes.

## What is and is not supported

Supported: the explicit HD1910 `train-walk` path, matching-profile resume,
normalized final export, stamped standalone ONNX eval/profile resolution, and
common policy-preview metadata routing. XL330 remains the default, so HD1910
must be selected deliberately.

The frozen training profile uses P=5, nominal battery range 7.4–8.0 V, a 7.0 V
sag floor and 3–6 physics-step bus delay. A recorded delay-disabled profile is
also recognized. These are upstream simulation settings, not measurements of
this user's physical servo chain. Parameter-file `max_velocity=100` is a target
rate-limiter setting, not a measured no-load shaft speed. JSON `q_offset` and
`command_delay` are not added a second time to the runtime path.

Out of scope:

- all legacy Teach/custom behavior recipes, XL330 teacher policies and XML→BAM
  curricula being automatically valid HD1910 workflows; they must be adapted
  and tested separately;
- a new HD1910 browser task selector or complete GUI acceptance run;
- body geometry, mass distribution, inertia, sensor processing and full
  controller/domain-randomization alignment calibrated to this user's build;
- reproducing every physical firmware feature such as derivative/integral
  modes, protection logic or encoder quantization not represented by the pinned
  BAM model;
- GPU/CPU full-trajectory equivalence or an HD1910 throughput benchmark;
- long training, true gait quality, physical servo commands or sim2real testing.

No robot, serial hardware or motor register was accessed. Earlier XL330-based
local experiments have not been relabeled as HD1910-trained policies.

## Execution note

The executor completed the 99-test safety revision and refreshed its patch, then
stopped because its provider's daily quota was exhausted. The coordinating agent
reviewed the remaining artifacts, fixed server-level identity checks/error
handling, added two regressions, ran the final 101/301 test commands above,
refreshed the patch and corrected delivery instructions. Stale intermediate
89-test/99-test claims are superseded by this final report.
