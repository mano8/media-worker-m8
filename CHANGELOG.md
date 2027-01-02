# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project adheres
to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- **Dependencies:** the `pydantic_settings` floor is `>=2.16.4`, and the
  shipped lock moves narrowly from `pydantic-settings` 2.14.2 to 2.17.0.
  Its behavior changes don't reach `WorkerConfig`: `.env` lines without
  `=` are now ignored, empty dotenv extras are kept (the config uses
  `extra="ignore"`), and the secrets directory prefers the exact-name file
  (the worker reads `*_FILE` through its own source).
- **CI:** `pip-audit` ignores GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940,
  Pillow `ImageMath`). No patched Pillow exists, and the worker uses PIL
  only for `Image.open` header probes. The ignore goes when Pillow
  publishes the fix.

## [1.0.7] - 2026-12-15

Security patch: configuration errors no longer print configuration values.
No job payload, task or dependency change. `__version__` moves to `1.0.7`.

### Security

- **Configuration errors no longer print configuration values.** A
  `WorkerConfig` validation error used pydantic's default text, which
  appends `input_value=`. For the production refusal, a model-level check,
  that is the whole input dict, so the boot log showed a shortened repr
  holding values read from the environment, `.env` or a `*_FILE` mount:
  the live `T36g` check printed an S3 access key that way. For a field
  error it is the rejected value itself. `model_config` now sets
  `hide_input_in_errors=True`. Errors still name the field and the rule.
  Tests assert that neither a production refusal nor a field error repeats
  a value.

## [1.0.6] - 2026-12-15

Bug-fix release (media-documents plan `T36g`): the worker reads the `*_FILE`
secrets that `media-service-m8`'s production overlay mounts. No job payload,
task or dependency change. `__version__` moves to `1.0.6`.

### Fixed

- **The worker reads `*_FILE` secrets.** The production overlay of
  `media-service-m8` (`hardened_media_m8/docker-compose.production.yml`) gives
  `media_worker` four Docker secrets as `MEDIA_INTERNAL_SERVICE_TOKEN_FILE`,
  `MEDIA_REDIS_PASSWORD_FILE`, `S3_ACCESS_KEY_FILE` and `S3_SECRET_KEY_FILE`.
  `WorkerConfig` had no source for them, so all four were ignored. Because
  the overlay's `worker.env.production.example` also left `ENVIRONMENT`
  commented, the worker booted as `local` with the default token `changethis`
  and no S3 credentials, and its callbacks and storage calls then failed.
  `WorkerConfig` now has a `*_FILE` source adapted from `auth_sdk_m8`'s: for
  any field `FOO`, `FOO_FILE` names a file whose stripped contents set `FOO`.
  It ranks below constructor arguments and above the environment and `.env`,
  whose relative order is unchanged. A `*_FILE` that names a missing file
  fails at boot with the variable's name, never a value.

### Operator note

- **Production overlay users:** the overlay's worker never worked before this
  release. With this fix the four secrets are read from `/run/secrets/`. Set
  `ENVIRONMENT=production` in `worker.env.production` (the `media-service-m8`
  template now does) so the worker refuses to boot on a missing,
  empty or `changethis` secret, and check that each of the four
  `./secrets/*.txt` files exists and holds the value media-service uses.
  No other stack passes the worker a `*_FILE` variable, so other deployments
  see no change.

## [1.0.5] - 2026-12-13

Bug-fix release: `imgtools_m8` `2.2.0`. No job payload or task change.
`__version__` moves to `1.0.5`.

### Fixed

- **PNG variants of 32-bit integer images work again.** `1.0.3` moved the lock
  to `pillow==13.0.0` while it still pinned `imgtools-m8==2.1.4`. Pillow 13
  refuses to write a mode `I` image as PNG, and Pillow 12 used to clip it to
  16 bits. So a 32-bit TIFF (`image/tiff` is an upload type of
  `media-service-m8`) requested as a PNG variant failed with
  `OSError: cannot write mode I as PNG` in `1.0.3` and `1.0.4`. `imgtools_m8`
  `2.2.0` converts `I` to `I;16` before PNG, so the output equals Pillow 12's.

### Changed

- **`imgtools-m8` `2.1.4` → `2.2.0`** in `worker/requirements_prod.lock`
  (`pip-compile --upgrade-package imgtools-m8`, Python 3.14). No other pin
  moves. The hashes equal PyPI's wheel and sdist. The floor moves to
  `imgtools_m8>=2.2.0`. `2.2.0` also raises its own Pillow floor to
  `>=13.0.0`, matching the worker's, so the note on `Pillow` in
  `requirements_base.txt` holds again.

## [1.0.4] - 2026-12-13

Release-pipeline and dependency release (media-documents plan `T36d`, its
`T36e`). No job payload or task change. It is the first release published by the
pushed-digest pipeline below, and it carries Dependabot's first updates and a
refreshed Debian patch layer. `__version__` moves to `1.0.4`.

### Security

- **Debian patch layer refreshed.** Trivy 0.71.0 reports 8 fixed HIGH
  findings in the published `1.0.3` image (both platforms):
  CVE-2026-136270 in glibc (`libc6`, `libc-bin` `2.41-12+deb13u5`, fixed in
  `+deb13u6`), and CVE-2026-107494 and CVE-2026-124709 in OpenSSL
  (`openssl`, `libssl3t64`, `openssl-provider-legacy` `3.5.9-1~deb13u1`,
  fixed in `3.5.10-1~deb13u1`). The Dockerfile's `apt-get upgrade -y` takes
  the fixed packages at build time, so the `1.0.4` image carries them; the
  release's blocking scan checks it.
- **The release scans and inventories the digest it pushes** (media-documents
  plan `T36d`, audit item 4). `docker-publish.yaml` used to run Trivy and the
  SBOM on a separately built `:scan` image (arm64 Trivy on a second one), then
  push a third, multi-arch build. They shared the build cache, but nothing
  proved that the scanned image was the published one. A release now pushes
  the multi-arch index by digest with no tag, reads each platform's image
  manifest from that index, and runs the blocking Trivy scan, the JSON report
  and the SPDX SBOM on the `linux/amd64` and `linux/arm64` digests, read from
  the registry. It then signs the index and only then adds the release tags,
  checking that each tag names the scanned digest. A failing scan stops the
  job, so the digest stays untagged and unsigned. The release assets are now
  per platform: `sbom.linux-{amd64,arm64}.spdx.json` and
  `trivy-results.linux-{amd64,arm64}.json`, in place of `sbom.spdx.json` and
  `trivy-results.json`. A `workflow_dispatch` run builds both platforms and
  pushes nothing; the never-pushed `dev` tag is gone.
- `aquasecurity/trivy-action` is pinned to `v0.36.0`'s commit
  (`ed142fd…`, with the tag as the comment) in `CI.yaml` and
  `docker-publish.yaml`, in place of the untagged `bfa4b33… # master`. The only
  action change between the two is the default Trivy binary, so every step
  sets `version: v0.71.0`, the scanner the previous pin ran.
- `.github/dependabot.yml` is new: monthly updates for the workflow actions,
  the Python dependencies and the Dockerfile base image, as in the fleet's
  other services. Every action is pinned to a release tag's commit with the
  tag as a comment, which Dependabot can follow.

### Changed

- **pydantic `2.13.5` → `2.14.4`** in `worker/requirements_prod.lock`, with
  `pydantic-core` `2.46.5` → `2.50.5` and `typing-inspection` `0.4.2` →
  `0.4.5` (`pip-compile --upgrade-package`, Python 3.14); no other pin moves.
  The `pydantic` floor moves to `>=2.14.4` (Dependabot #25).
- `Pillow` floor `>=12.2.0` → `>=13.0.0` (#27): the lock already ships
  `13.0.0`, the release with the decoder fixes of `1.0.3`.
- Development floors: `coverage>=7.18.0` (#26), `pip-audit>=2.10.1` (#23),
  `setuptools>=84.2.1` (#22).
- Workflow actions: `actions/setup-python` v7.1.0 (#20),
  `codecov/codecov-action` v7.1.1 (#19), `docker/metadata-action` v6.2.0
  (#18), `anchore/sbom-action` v0.24.4 (#17, syft v1.23.0 → v1.57.2) and
  `sigstore/cosign-installer` v4.1.4 (#21). Each SHA was checked against its
  tag, and each input the workflows pass against the new `action.yml`.

### Fixed

- The SBOM steps set `SYFT_DEFAULT_IMAGE_PULL_SOURCE`, which syft does not read.
  They now set `SYFT_SOURCE_IMAGE_DEFAULT_PULL_SOURCE`, so syft reads the pushed
  digest from the registry, not through the runner's Docker daemon (#28).

### Tests

- `tests/test_dependency_lock.py`: every locked version satisfies the specifier
  its requirement file declares, so a raised floor without a regenerated lock
  fails.
- `tests/test_publish_scans_pushed_digest.py` replaces
  `tests/test_publish_scans_every_platform.py`: every Trivy reference is a
  full-SHA pin with a release-tag comment and the same scanner version; one
  build, pushed by digest with no tag; the per-platform digests read from the
  pushed index; a blocking scan, a JSON report and an SBOM on each pushed
  platform digest; push, then scans, then the signature, then the tags; only
  the tag step names the tags and it checks the scanned digest; no step after
  a scan runs on failure.

## [1.0.3] - 2026-12-03

Security release for the shipped lock. No job payload, task or behaviour
change. `__version__` moves to `1.0.3`.

### Security

`pip-audit -r worker/requirements_prod.lock` reported 62 known
vulnerabilities in four packages. Moved narrowly with
`pip-compile --upgrade-package` (Python 3.14):

- **Pillow `12.3.0` → `13.0.0`**: PYSEC-2026-4326 … PYSEC-2026-4343, decoder
  and encoder memory-safety and DoS fixes (raw `P;2L`/`P;4L` decoders, TIFF
  encoder use-after-free and ColorMap over-read, FlashPix tile overflow,
  multi-frame loaders, XBM ReDoS, and others). 13.0.0 is the only fixed
  release. The worker probes untrusted uploads with Pillow
  (`worker/image_guard.py`), and `imgtools_m8` 2.1.3's own suite passes on
  13.0.0. The `Pillow>=12.2.0` floor already admits it.
- **PyJWT `2.13.0` → `2.15.1`**: CVE-2026-102268 (critical) and the PyJWT
  advisories fixed in `2.14.0`/`2.15.0`.
- **urllib3 `2.7.0` → `2.8.0`**: CVE-2026-97687, CVE-2026-97689.
- **certifi `2026.6.17` → `2026.10.18`**: GHSA-6q48-6c7w-9gw2 (critical).

The lock is now resolved from PyPI. The header no longer records
`--no-index`, the local-wheelhouse flag the previous resolve used.

### Changed

- **Lock moves to `media-sdk-m8` `1.0.2` and `imgtools-m8` `2.1.4`** (were
  `1.0.0` and `2.1.3`), narrowly with `--upgrade-package <name>==<version>`.
  Neither release changes an API or a runtime dependency the worker resolves:
  media-sdk-m8 `1.0.1`/`1.0.2` move only its CI constraints, and imgtools_m8
  `2.1.4` caps its `dnn` extra below OpenCV 5.1, an extra the worker does
  not install. The floors `media-sdk-m8>=1.0.0,<2.0.0` and
  `imgtools_m8>=2.1.3` stay.

### Documentation

- Every key in `worker/.env.example` and `docker_compose/worker.env.example`
  is documented, and each secret is exactly `changethis` with a `# Value:`
  comment giving its length and character rules. `docker_compose/README.md`
  lists the env file, the service that reads it and the required values
  (#11).

## [1.0.2] - 2026-09-23

Shipped-library-generation alignment — `B29-align-shipped-library-generation`
(Wave 6d) of the workspace's consumer-alignment closure plan, finding `G22`:
every service in the fleet was tested on a library graph none of them shipped.
CI installs `requirements_dev.txt`'s `>=` floors, which resolve to the current
generation; `requirements_prod.lock` pinned an older one, so the tested graph
and the released graph had never been the same. This repository is the only one
of the five already published at the version the fix would otherwise have
ridden, so it takes its own patch release. No behaviour, job-contract or
payload change.

### Changed

- **`imgtools_m8` moves to the published `2.1.3`.** The floor in
  `worker/requirements_base.txt` rises from `>=2.1.1` to `>=2.1.3` and the
  shipped lock pins `imgtools-m8==2.1.3` with its PyPI hashes. `2.1.2` and
  `2.1.3` change only `imgtools_m8`'s own tooling (ruff target, CI, dev
  requirements); its declared dependencies are identical to `2.1.1`'s, so no
  other lock line moves. Regenerated inside the Dockerfile's pinned
  `python:3.14-slim` digest, PyPI only, with
  `pip-compile --generate-hashes --no-emit-index-url --upgrade-package imgtools-m8`.

- **The shipped lock moves onto the generation CI already tests against.**
  Exactly one declared pin moves — `pydantic` — plus `pydantic-core`, which is
  its hard `==` peer. The lock was regenerated with
  `pip-compile --generate-hashes --no-emit-index-url --upgrade-package pydantic==2.13.5`,
  never a blanket `--upgrade`, so no other line in the ~50-distribution graph
  moved. Read out of the built images (`python -c "importlib.metadata.version"`;
  the runtime image ships no pip):

  | Package | Published `1.0.1` image | This release |
  | --- | --- | --- |
  | `pydantic` | `2.13.4` | **`2.13.5`** |
  | `pydantic-core` | `2.46.4` | **`2.46.5`** |
  | `pydantic-settings` | `2.14.2` | `2.14.2` (unchanged) |
  | `media-sdk-m8` | `1.0.0` | `1.0.0` (unchanged) |
  | `imgtools-m8` | `2.1.1` | `2.1.1` (unchanged) |

  This worker declares neither SQLAlchemy nor sqlmodel, so the other two pins
  of the fleet-wide target generation (SQLAlchemy `2.0.54`, sqlmodel `0.0.46`)
  have nothing to move here.

### Added

- **`test-shipped-lock` — a CI job that actually runs the shipped set.**
  `pip-audit` and Trivy *scan* the lock; neither *executes* it, so until now
  nothing in this repository ever ran a test against the graph the release
  image installs. The new job installs
  `worker/requirements_prod.lock` with `--require-hashes` exactly as the
  Dockerfile does, derives a constraints file from it
  (`scripts/shipped_lock_env.py --emit-constraints`), adds the test tooling on
  top without dragging any shipped package forward, re-asserts that every lock
  pin is still installed at its locked version (`--verify`), and then runs the
  full suite at the 100 % coverage gate. Copied from `prompt-engine-m8`, the
  one repository in the fleet that already had it.
- **`scripts/shipped_lock_env.py`** — the lock-parsing helper the job above
  needs: `--emit-constraints` writes `name==version` for every pin, `--verify`
  fails if the environment has drifted from the lock in either direction.

### Fixed

- **The shipped lock is a Linux resolve again, and names no sibling
  checkout.** Pre-publish hardening, `B30-pre-publish-hardening` leg 2
  (finding `G24`). `worker/requirements_prod.lock` still pinned
  **`colorama==0.4.6`** with no environment marker (a Windows-only shim under
  `click`, left by a Windows regeneration) and carried an active
  `--find-links ../../media-sdk-m8/dist` option, a path into a parent
  checkout inside a release build input. The lock was regenerated inside the
  Dockerfile's own pinned `python:3.14-slim` digest, resolving from PyPI only
  (`media-sdk-m8==1.0.0` resolves there with the hashes already recorded),
  with no `--upgrade` of any kind. Exactly two things leave — the
  `--find-links` line and the `colorama` block — and the autogenerated
  header comment loses the flag. Nothing else moves. Read out of the built
  images:

  | Distribution | `main` before this fix | This release |
  | --- | --- | --- |
  | `colorama` | `0.4.6` | **absent** |
  | every other distribution (31) | unchanged | unchanged |

### Security

- **A lock that only resolves where it was made is now refused.**
  `scripts/shipped_lock_env.py --check-portable` runs first in
  `test-shipped-lock` and fails on a `--find-links`/`-f`/`--index-url`/
  `--extra-index-url`/`-e` option, on any filesystem path, and on a short,
  commented deny-list of platform-only distributions (`colorama`, `pywin32`,
  `pywin32-ctypes`, `pywinpty`). It read the previous lock as not portable
  (both lines above) before the regeneration. Until now nothing asserted the
  platform a lock was generated on, so the next Windows regeneration would
  have put `colorama` back silently. The same check is in all five service
  repositories. `tests/test_shipped_lock_portability.py` pins its behaviour
  and its place in the job.
- **The arm64 image is scanned before it is pushed.** `docker-publish.yaml`
  scanned a `linux/amd64` build and then pushed a separate
  `linux/amd64,linux/arm64` build, so the arm64 image reached the registry
  unscanned (finding `G31`(a), leg 8). A second single-platform `load: true`
  build under the QEMU the workflow already installs is now Trivy-gated at
  the same settings before the push. `tests/test_publish_scans_every_platform.py`
  fails if any pushed platform lacks its own blocking scan. Both
  architectures of this release read **0** CRITICAL/HIGH locally.

## [1.0.1] - 2026-09-20

Debian patch-layer convergence — `B23-converge-patch-layer` (Wave 6) of the
workspace's consumer-alignment closure plan, finding `G18`; the form is
recorded once, in the workspace's `.workspace/context/debian-patch-layer.md`,
and the five service images now carry it byte-for-byte. Image-only patch
release: no job contract, payload, or dependency change; the worker still
consumes `media_sdk_m8`'s contracts unchanged and reports to `media-service-m8`
over the same internal API.

### Security

- **The runtime image's Debian layer is now the fleet's one form:**
  `apt-get update && apt-get upgrade -y`, nothing exact-pinned, nothing
  installed that the base does not already ship. The seven exact `=`
  pins (`openssl`, `libssl3t64`, `openssl-provider-legacy`, `gzip`,
  `libpcre2-8-0`, `libsqlite3-0`, `perl-base`) are gone and `apt-get
  upgrade -y` is back: each of those pins was raised by hand per advisory
  (`1.0.0`'s Security entry is the worked example) and froze the image on
  the pinned version until the next hand-raise, while every *other* Debian
  package moved only when the base digest moved. Now every package is raised
  on every build, and the next advisory needs no commit here.
  Mirrors `media-service-m8` `3.0.2`.
- **Base image raised to the current `python:3.14-slim` digest
  `caaf356f40667c496d405780745b9ac25771c189a51dfcc42430d531ea09f8a2`**
  (Debian 13.7, Python 3.14.7, created 2026-09-19), from `83ff1d…` (Debian 13.6, which
  "predates the 13.7 point release" — the reason the seven pins existed).
  All five service images now pin this same digest, and from here on base
  digests move together — on advisory or on cadence, never one repository
  alone. Measured inside the new base: every package this fleet had ever
  pinned ships at or above its pinned version (`openssl` `3.5.7-1~deb13u2`,
  `gzip` `1.13-1+deb13u1`, `libpcre2-8-0` `10.46-1~deb13u2`, `libsqlite3-0`
  `3.46.1-7+deb13u2`, `perl-base` `5.40.1-6+deb13u1`), so `upgrade -y` is a
  no-op today and self-heals from the next advisory on.
- **`anyio` `4.14.1` → `4.14.2` in `worker/requirements_prod.lock`** — CVE-2026-63374
  (CRITICAL, TLS certificate spoofing via IDNA 2003 host-name encoding in
  `TLSStream`) and CVE-2026-63349 (HIGH, `run_process`/`open_process`
  retaining the parent's supplementary groups), both published 2026-09-18,
  after this repository's last green `trivy-image` run on `main`. Transitive
  (under `httpx`), so the hash-locked release set is the only place it
  appears; regenerated with `pip-compile --upgrade-package anyio==4.14.2`,
  so exactly one version line moves. Found by this release's own pre-PR
  Trivy read — the gate's freshness limit, not a property of the diff.
- Verified before the change was proposed: `docker build --no-cache` green
  on the new Dockerfile; Trivy at the `trivy-image` gate's own settings
  (`severity: CRITICAL,HIGH`, `ignore-unfixed: true`) reports **0**
  findings; inside the built container `openssl version` reads
  `OpenSSL 3.5.7`, `dpkg-query -W openssl libssl3t64 gzip libpcre2-8-0 libsqlite3-0
  perl-base` reads the 13.7 versions above, and `curl` is not installed.

## [1.0.0] - 2026-09-13

**Major: the `MINIO_*` → `S3_*` rename ships with no shim.** Object-storage backend migration plan, Waves 1-2
(`T9-consumers-repin`, `T11-worker-s3-rename`); folded into one release here
per the workspace's Wave 6c one-bump-per-unpublished-release rule
(`.workspace/context/version-sources.md`) since neither step took a version
number of its own. No Wave 3+ (SeaweedFS backend swap) content applies to
this repository — the worker only consumes `media_sdk_m8`'s storage client,
so the backend swap is invisible here; `T22-hygiene-dir-names` and the rest
of Waves 3-4 touched `media-service-m8`, `fa-ui-m8` and `security-tests-m8`
only.

### Security

- **Patched the runtime image past the Debian 13.7 point-release CVEs.** The
  `trivy-image` gate reported 12 findings (9 HIGH, 3 CRITICAL) against the
  pinned `python:3.14-slim` base: `gzip` (CVE-2026-41992), `libpcre2-8-0`
  (CVE-2026-86145, CVE-2026-89161), `libsqlite3-0` (CVE-2026-11822,
  CVE-2026-11824) and `perl-base` (CVE-2026-13221, CRITICAL). Debian shipped
  all four fixes in the 13.7 point release (2026-09-12) via `trixie` main, but
  the current upstream `python:3.14-slim` digest was built 2026-09-01 and
  still carries the vulnerable versions (verified by reading the new image's
  `/var/lib/dpkg/status`), so a base bump could not collect them. The four
  packages are exact-pinned in `worker/Dockerfile`'s existing apt patch
  layer alongside the OpenSSL pins: `gzip=1.13-1+deb13u1`,
  `libpcre2-8-0=10.46-1~deb13u2`, `libsqlite3-0=3.46.1-7+deb13u2`,
  `perl-base=5.40.1-6+deb13u1`. No `.trivyignore` entry added.

### Changed

- **Renamed the storage settings `MINIO_*` → `S3_*`** (`T11-worker-s3-rename`,
  object-storage backend migration plan, Wave 2). `worker/config.py`'s
  `WorkerConfig` now declares `S3_ENDPOINT`, `S3_USE_SSL`, `S3_REGION`,
  `S3_ACCESS_KEY` and `S3_SECRET_KEY` in place of `MINIO_HOST`/`MINIO_PORT`/
  `MINIO_USE_SSL`/`MINIO_REGION`/`MINIO_ACCESS_KEY`/`MINIO_SECRET_KEY`, and
  `S3_PRESIGNED_URL_EXPIRE_SECONDS` in place of
  `MINIO_PRESIGNED_URL_EXPIRE_SECONDS`. `MINIO_HOST`/`MINIO_PORT` collapse into
  the single `S3_ENDPOINT` netloc, mirroring `media-service-m8`'s
  `T10-settings-s3-rename`; a new `_validate_s3_endpoint` field validator
  (ported from that same commit) keeps the port-range guarantee the separate
  `MINIO_PORT: int` field gave and rejects a scheme-carrying value — the
  worker has no separate public endpoint to distinguish this from. Backend is
  still MinIO throughout; nothing observable changes at the storage boundary,
  only the variable names naming it.
  **This is a pure rename, with no deprecation shim** — unlike
  `media-service-m8`'s `Settings` (`extra="forbid"`), `WorkerConfig` already
  uses `extra="ignore"`, so an unmigrated `MINIO_*` deployment falls back to
  this config's own defaults/empty values rather than failing to load; the
  production fail-closed credential gate (`_fail_closed_credentials_in_production`)
  still refuses an empty/placeholder `S3_ACCESS_KEY`/`S3_SECRET_KEY` exactly as
  it refused the `MINIO_*` names before. The `MEDIA_INTERNAL_SERVICE_TOKEN !=
  S3_SECRET_KEY` isolation assertion (S8) and the `_is_unsafe` credential
  checks are unchanged in behaviour, only in the field name they read.
  `worker/.env.example` and `docker_compose/worker.env.example` (this
  repository's own copies) and `README.md`'s settings table move to the new
  names in the same commit, per the workspace env-policy sync rule; the seven
  stack-level `worker.env.example`/`worker.env.production.example` files in
  `media-service-m8` and `fa-ui-m8` are `T12-env-docs-sweep`'s scope, not this
  step's.
  Full suite 110 passed (was 99; 11 new cases cover the endpoint validator's
  accept/reject branches, ported from `media-service-m8`'s own `S3_ENDPOINT`
  test set), 100% coverage; ruff format/check and mypy clean; bandit clean.
  Ruff check's 4 `E402` findings in `tests/conftest.py` are pre-existing and
  unrelated (same finding `T9` recorded).

- **Repointed to `media-sdk-m8` `0.8.0`** (`T9-consumers-repin`, object-storage
  backend migration plan, Wave 1). `worker/requirements_base.txt`'s floor
  moves `>=0.7.0,<0.8.0` → `>=0.8.0,<0.9.0`; the direct `minio>=7.2.18` pin is
  dropped, since `media-sdk-m8` 0.8.0 no longer depends on it and no worker
  code imports it directly (confirmed by grep). `worker/requirements_prod.lock`
  was regenerated with `pip-compile`; the boto3/botocore closure now flows
  through transitively via the SDK. No worker source changed: `worker/config.py`,
  `worker/settings.py` and `worker/tasks.py` still import `ObjectStorageConfig`
  / `ObjectStorage` — both remain valid names in `0.8.0`
  (`T11-worker-s3-rename` owns the `MINIO_*` → `S3_*` vocabulary rename in
  Wave 2). Full suite 99 passed, 100% coverage; ruff/mypy/bandit clean (ruff
  check's 4 `E402` findings in `tests/conftest.py` are pre-existing and
  unrelated, confirmed via `git stash`). Verified against a real, pinned
  MinIO container (`quay.io/minio/minio:RELEASE.2025-09-07T16-13-09Z.hotfix.
  7aa24e772`, the same tag every stack in this fleet pins): `storage_config()`
  → `ObjectStorage` round-tripped `HeadBucket`, `PutObject`, `HeadObject`, the
  chunked `stream_object` read, and `DeleteObject` — confirming the SDK swap
  alone changes nothing observable at the worker's storage boundary.
  **`media-sdk-m8@0.8.0` is not yet published to PyPI** at the time of this
  commit (only `0.7.0` is; `pip index versions media-sdk-m8` confirms), so
  this pins ahead of that publish — the same inversion this fleet has
  recorded twice before for Docker image tags
  (`.workspace/context/version-sources.md`, `media-service-m8` `2.1.0` and
  `2.1.1`). `pip install --require-hashes -r worker/requirements_prod.lock`
  and a Docker image build from this branch will fail until
  `media-sdk-m8@0.8.0` is published; the regenerated lock was proven correct
  in the interim by installing it in an isolated venv against a locally built
  `0.8.0` wheel via `--find-links`. The window closed on 2026-09-15 when
  `media-sdk-m8@1.0.0` was published: the wheel PyPI serves does not
  hash-match the locally built one (build metadata differs), so the lock's
  `media-sdk-m8` entry was re-pinned to the published wheel and sdist
  hashes. `pip install --require-hashes` now resolves clean against PyPI.
  The same publish surfaced a leftover from the `minio` drop: the runtime
  stage's post-`pip uninstall` import guard in `worker/Dockerfile` still
  imported `minio`, which no longer ships in the image; it now imports
  `boto3`, the SDK's storage transport, so the guard keeps covering the
  storage path.

## [0.4.1] - 2026-08-26

### Security

- **Raised the runtime OpenSSL pin to `3.5.7-1~deb13u2`** (CVE-2026-14456 —
  denial of service via unbounded memory growth in the QUIC server). The
  published `0.4.0` image ships `3.5.6-1~deb13u2` and is affected; this release
  exists only to replace those bits. No worker code, task registration, payload
  schema or dependency floor changed — `0.4.0` and `0.4.1` are interchangeable
  at runtime.
- The patch block in `worker/Dockerfile` uses exact-equals apt pins, so it
  freezes the image at whatever version it names. That is what held `0.4.0` on
  the vulnerable OpenSSL after the advisory landed: raising the base image
  digest alone would not have moved it. Each new OpenSSL advisory requires this
  block to be raised explicitly.

## [0.4.0] - 2026-08-25

### Added

- **Delegated archive assembly (`P2 U11`).** `build_export_archive` validates the
  SDK-owned `ExportArchiveJobPayload`, streams source objects into a temporary
  ZIP, streams the finished file to storage, presigns it, and reports
  processing/completed/failed through media-service's token-guarded callback.
  Source-size drift and storage failure are terminal, clean up the deterministic
  target, and never publish a partial URL.
- `tests/test_changelog_version_parity.py` — asserts `worker.__version__` has a
  matching `## [x.y.z]` heading in `CHANGELOG.md` and that those headings are
  unique, so a release can no longer ship undocumented
  (`A32-changelog-version-parity`).
- `.markdownlint.yaml` — the fleet-baseline `MD024` `siblings_only` rule, so the
  Keep a Changelog format (which repeats `### Added` / `### Changed` across
  releases) stops failing Codacy (`A34-changelog-md024-baseline`).
- `.gitattributes` enforcing LF line endings and marking binary files.
- `AGENTS.md` and `REPOSITORY_CONTEXT.md` documenting the worker's role,
  boundaries, and the `imgtools_m8`-consumer-of-record rule.

### Changed

- **`media-sdk-m8` floor raised `>=0.6.0,<0.7.0` → `>=0.7.0,<0.8.0`.** `0.7.0`
  adds `ObjectStorage.put_object_stream`, the write-side counterpart of
  `stream_object`, for a consumer streaming an already-assembled payload into
  storage. The archive task now calls it; the shared floor keeps both
  `media-sdk-m8` consumers on one SDK version, which the previous `<0.7.0`
  upper bound would otherwise split, since under the SDK's 0.x SemVer a minor
  is breaking and the bound is deliberate.
  - **Reflected in `worker/requirements_prod.lock` after publication.** The
    lock was regenerated with `pip-compile --generate-hashes` on Linux against
    the published `media-sdk-m8` `0.7.0` artifacts. No second SDK release or
    version bump is required for this work.
- **Version bumped `0.3.0` → `0.4.0`** to align with the fleet version matrix.
  The only runtime change in this release is the additive
  `build_export_archive` task above; `scan_object` and `generate_variants`
  are unchanged, and everything else is tooling, lint and documentation.
- `.codacy.yml` excludes the repository's documentation files from analysis.
- **Base image digest bumped** for both `worker/Dockerfile` stages,
  `python:3.14-slim@sha256:c845af93…` → `@sha256:83ff1d24…`. The pinned digest
  was built 2026-05-19 and carried `util-linux` `2.41-5`, which Debian has since
  fixed in `2.41.5-0+deb13u1`; Trivy reported the resulting `CVE-2026-53612`,
  `-53613`, `-53614` and `-53615` 36 times — the same four CVEs across the nine
  binary packages built from that one source — and the `trivy-image` gate blocks
  the PR on HIGH findings. Nothing was added to a `.trivyignore`: the fix
  existed upstream, so the pin moved to collect it.
- **`pip`, `setuptools` and `wheel` removed from the runtime image stage.** The
  newer base bundles `setuptools 70.3.0` (`CVE-2025-47273`), which the previous
  digest did not — so the bump above traded 36 `util-linux` findings for 2
  `setuptools` ones. The entrypoint is `arq` and the image is built from a
  hash-locked set that never installs at run time, so the installer tooling is
  pure attack surface; removing it ends that class of finding rather than
  re-chasing a `setuptools` pin on every base-image bump. The uninstall is
  ordered after `COPY --from=builder` so the builder tree cannot reintroduce it,
  and is followed by an import check of the full runtime dependency graph, which
  fails the build if anything actually needed `pkg_resources` at import time.
- **CI test matrix floor raised to Python 3.12 (3.11 dropped)**, matching the
  fleet's accepted 3.12–3.14 range (`A32` follow-up). The Codecov and Codacy
  coverage uploads were conditioned on the 3.11 leg, so both moved to 3.12 with
  it — dropping the leg alone would have silently stopped every coverage upload.
- **`media-sdk-m8` floor raised `>=0.5.1` → `>=0.6.0,<0.7.0`.** The upper bound
  is new: under the SDK's 0.x SemVer a minor bump is breaking (`0.6.0` itself
  raises its Python floor to 3.12), so an unbounded floor would keep pulling
  breaking minors.
- **`imgtools_m8` floor raised `>=2.1.0` → `>=2.1.1`**, and
  `requirements_prod.lock` regenerated on Linux against the published releases.
  The lock this release ships hash-pins `imgtools_m8==2.1.1` and
  `media-sdk-m8==0.7.0` — the `0.6.0` lock produced by this step was superseded
  within the same release by the floor raise above. The regeneration also drops
  `colorama` — a Windows-only transitive of `click` that entered the lock from a
  Windows host and was never installable in the `python:3.14-slim` image, the
  same correction `media-service-m8` applied to its own lock.
- **4 further `RUF100` findings cleared in `tests/conftest.py`** — the same
  unpinned-ruff drift as the 20 below, surfacing after those were fixed. The
  four `# noqa: E402` directives on the post-env imports are unused, because
  ruff's default set does not enable `E402`. The directives were removed rather
  than suppressed, and the ordering constraint they documented — the worker
  package must not be imported before the deterministic test env is set, since
  `WorkerConfig` resolves at import time — is now stated as a comment above the
  import block, where a rule-set change cannot silently drop it.
- **20 `ruff check` findings fixed** (9 `I001`, 7 `RUF100`, and one each of
  `B017`, `BLE001`, `RUF012`, `SIM102`). All predated this release: `ruff.toml`
  declares only `line-length` and `exclude`, so the repository inherits ruff's
  default rule set, and CI installs ruff unpinned — the default set widening in
  ruff 0.16 turned them red. The two that are not mechanical are recorded here:
  `worker/tasks.py`'s variant-loop `except Exception` is the job-failure
  boundary and keeps its catch-all behaviour under an explicit `noqa` with that
  rationale, and `tests/test_image_guard.py` now asserts the `OSError` that
  `decoded_pixel_count` documents rather than a bare `Exception`.

## [0.3.0] - 2026-07-03

### Security

- The AV scan path now **streams** the source object to ClamAV chunk-by-chunk
  instead of buffering the whole object in worker memory (security plan P1.2).
  `scan_object` sizes the object from storage metadata first — failing closed
  (quarantine, never `CLEAN`) when it exceeds `WORKER_MAX_SCAN_BYTES` or has an
  unknown size — then feeds the SDK `stream_object` iterator straight to the
  clamd `INSTREAM` socket via a small `_ChunkReader` file-like adapter, so worker
  memory stays bounded regardless of object size.
- `generate_variants` now refuses **decompression-bomb** images before the full
  decode (security plan P1.2): a header-only pixel preflight (`worker/image_guard.py`,
  Pillow `Image.open(...).size` — no raster is decoded) fails the job terminally
  when the source's `width × height` exceeds `WORKER_MAX_DECODED_PIXELS` (default
  50 MP). Pillow is used for the header read only; all rendering stays delegated
  to `imgtools_m8`.
- Worker concurrency is now bounded via `WORKER_MAX_CONCURRENT_JOBS` (ARQ
  `max_jobs`, default 4) so peak memory ≈ that count × the per-job source/decoded
  ceilings; documented alongside a container memory-limit recommendation.
- `WorkerConfig` now **fails closed** for unsafe runtime credentials (security
  plan P1.1). New `ENVIRONMENT` (`local`/`development`/`staging`/`production`)
  and `STRICT_PRODUCTION_MODE` settings mirror the auth/media services; under the
  production/strict posture the worker refuses to boot — at config import, not
  only behind the compose preflight — when `MEDIA_INTERNAL_SERVICE_TOKEN`,
  `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, or (whenever `MEDIA_REDIS_USER` is set)
  `MEDIA_REDIS_PASSWORD` is empty or still the `changethis` placeholder. `local`
  (the home-lab default) keeps tolerating the placeholders so the example stack
  boots; `.env.example` placeholders stay the literal `changethis`.
- `generate_variants` now refuses a variant job whose source object is not stored
  as an image (`image/*`) before any download or decode (security plan P0.1,
  worker-side defense in depth). The worker stats the source via the SDK and, on a
  non-image content type or a missing/stale object, fails the job terminally
  without spending decode work — a storage-only restatement of media-service's
  scan-readiness gate that adds no service-internal coupling.
- `generate_variants` now enforces local variant cost ceilings as defense in depth
  (security plan P0.3, worker-side). Even if a malformed or stale job bypasses
  media-service's request bounds, the worker refuses unsafe workloads at its own
  trust boundary and fails the job terminally: output fan-out per job
  (`WORKER_MAX_OUTPUTS_PER_JOB`, checked before any storage work), source object
  size (`WORKER_MAX_SOURCE_BYTES`, from metadata before download — an unknown size
  fails closed), total written output bytes (`WORKER_MAX_OUTPUT_BYTES`, before any
  variant is written), and a render wall-clock budget
  (`WORKER_IMAGE_PROCESS_TIMEOUT_SECONDS`, validated `<= WORKER_JOB_TIMEOUT_SECONDS`
  so the job fails cleanly before ARQ kills and retries it). media-service remains
  the request-policy owner; these are runtime-local safety ceilings. Source-byte
  streaming and decoded-pixel limits are addressed in plan item P1.2 (above).

### Added

- **Hash-locked production dependencies** (`worker/requirements_prod.lock`,
  finding 11.8): `pip-compile --generate-hashes` pins every transitive dep to an
  exact version + `sha256`; Dockerfile non-dev install enforces
  `pip install --require-hashes -r requirements_prod.lock`; `test_dependency_lock.py`
  locks the invariants in CI.
- **Supply-chain attestations** (`docker-publish.yaml`, finding 11.5): OIDC
  `id-token:write` + `attestations:write` permissions, `anchore/sbom-action` (SPDX
  JSON), `--provenance=mode=max`, and keyless `cosign sign` on every published
  image; SBOM + Trivy JSON uploaded as release assets. `test_ci_policy.py` guards
  digest pins, permissions, SBOM, provenance, cosign, and SHA-pinned action refs.
- **Single CI gate** (finding 11.7): stale `ci.yml` (unpinned refs, no
  attestation permissions) removed; `CI.yaml` is the sole CI gate. Policy tests
  `test_no_duplicate_ci_yml` / `test_ci_yaml_exists` / `test_ci_yaml_actions_are_sha_pinned`
  lock the invariant.
- Bootstrapped `media-worker-m8` — the async [ARQ](https://arq-docs.helpmanual.io/)
  worker that runs media-service-m8's background jobs off the media-owned Redis.
  The worker owns no database, is the sole `imgtools_m8` consumer, and reports
  results to media-service over its internal HTTP API (Bearer service token).
- `worker.tasks.scan_object` — antivirus scan task: downloads the object, scans
  it through a pluggable `Scanner`, reports `CLEAN` for clean bytes, and purges +
  reports `QUARANTINED` for infected bytes. Transient errors propagate so ARQ
  retries.
- `worker.tasks.generate_variants` — image-variant task: marks the job
  PROCESSING, renders every `VariantSpec` in one `process_image_async` call,
  matches each `VariantResult` to its spec by `name`, writes the bytes via the
  SDK `put_object`, registers each variant, and marks the job COMPLETED (or
  FAILED + error, terminal — no retry of a partially rendered job).
- `worker.scanner` — `Scanner` protocol, `ScanVerdict`, and the default
  `ClamAVScanner` (a thin clamd TCP client; no ClamAV binary or virus database is
  bundled in the image) plus a `get_scanner` factory.
- `worker.config.WorkerConfig` — self-contained pydantic-settings read from the
  worker's **own** environment (no media-service import); builds the shared-SDK
  `ObjectStorageConfig`. Covers the media Redis, MinIO, the media-service
  internal API URL + service token, the ClamAV daemon, and ARQ tuning.
- `worker.media_types.content_type_for_format` — maps an imgtools output-format
  name to a MIME type for variant uploads (the worker's only format knowledge).
- `worker.settings.WorkerSettings` — ARQ entrypoint (`functions`,
  `redis_settings`, `max_tries`, `job_timeout`, `keep_result`) with
  `on_startup`/`on_shutdown` hooks that build the per-process storage client,
  scanner, and HTTP client.
- `worker/Dockerfile` (`CMD ["arq", "worker.settings.WorkerSettings"]`, no ClamAV
  bundled) and `docker_compose/` with a `clamav` service (clamd on `3310`,
  healthcheck + signature-DB volume) and the `worker` service wired to the
  hardened media stack's networks (media Redis + MinIO + service token).
- Dependencies: `arq`, `redis` (<6 for arq), `httpx`, `clamd`,
  `imgtools_m8>=2.1.0`, `media-sdk-m8`, `minio`, `pydantic`/`pydantic-settings`.
- Code-quality config mirrored from media-service-m8 (`ruff.toml`, `mypy.ini`,
  `pytest.ini`, `.coveragerc`, `setup.cfg`, `.codacy.yml`) and CI
  (`CI.yaml`, `docker-publish.yaml`), targeting the `worker` package.
- Test suite with fakes for every live seam (clamd, imgtools, MinIO, HTTP).
  ruff/mypy/bandit clean; **100% line + branch coverage** (32 tests).
- `worker/.env.example` and `docker_compose/worker.env.example` (all secrets the
  literal `changethis`, with rules in comments).

### Changed

- Pin **`media-sdk-m8>=0.5.1`** (from `>=0.4.0`) to align with the fleet release
  train (SDK 0.5.1 → worker 0.3.0 → service 0.0.11). 0.5.0 added the
  `public_endpoint` flag to `ObjectMetadata`; 0.5.1 is a release-hygiene cut.
  The worker's consumed contracts and storage-client usage are unchanged; this is
  a floor-only bump. Lock regen deferred until 0.5.1 publishes to the index (lock
  stays self-consistent at 0.5.0 — dep-lock tests check name presence, not
  version). Version bumped to **0.3.0**.
- Pin **`media-sdk-m8>=0.4.0`** (from `>=0.1.0`) to stay aligned with the latest
  shared SDK. 0.3.0 added the `OutboxEventPayload` webhook contract; 0.4.0 adds
  the chunked `ObjectStorage.stream_object` read primitive. Version bumped to
  0.2.1.
- Bumped `arq>=0.28.0` (from `>=0.26.0`) — adds Python 3.14 support (the
  `worker/Dockerfile` base image) and pulls the cron-freeze (0.26.3) and
  task-retry race-condition (0.26.2) fixes; no API changes. Pinned `redis` to
  `>=5.3.1,<6.0.0`, making arq's hard `redis<6` constraint explicit/fail-closed.
