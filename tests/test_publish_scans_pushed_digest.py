"""The release scans and inventories the digest it pushed, then tags it (T36d).

The publish workflow used to scan and inventory a separately built ``:scan``
image, then push a multi-arch build: both shared the build cache, but nothing
proved that the scanned image was the published one. It now pushes the index by
digest with no tag, resolves each platform's image manifest from that index,
runs the blocking Trivy scan, the JSON report and the SPDX SBOM on each of those
digests, signs the index, and only then adds the release tags. A failed step
stops the job, so a digest whose scan fails is never tagged.

Every ``aquasecurity/trivy-action`` reference, in ``CI.yaml`` and
``docker-publish.yaml``, is a full commit SHA with its release tag as a comment,
in place of an untagged ``master`` commit, and Dependabot follows the actions.

The workflows are parsed with PyYAML; no Docker or network access is needed.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = REPO_ROOT / ".github" / "workflows"
DOCKER_PUBLISH_YAML = WORKFLOWS / "docker-publish.yaml"
CI_YAML = WORKFLOWS / "CI.yaml"
DEPENDABOT_YML = REPO_ROOT / ".github" / "dependabot.yml"

RELEASE_ONLY = "github.event_name == 'release'"
_TRIVY_PIN = re.compile(
    r"^\s*(?:- )?uses: aquasecurity/trivy-action@(?P<sha>[0-9a-f]{40})"
    r" # (?P<tag>v\d+\.\d+\.\d+)\s*$"
)


def _steps() -> list[dict[str, Any]]:
    workflow = yaml.safe_load(DOCKER_PUBLISH_YAML.read_text(encoding="utf-8"))
    return workflow["jobs"]["build-and-push"]["steps"]


def _with(step: dict[str, Any]) -> dict[str, Any]:
    return step.get("with") or {}


def _uses(step: dict[str, Any], action: str) -> bool:
    return str(step.get("uses", "")).startswith(f"{action}@")


def _push_index(steps: list[dict[str, Any]]) -> int:
    pushes = [
        i
        for i, step in enumerate(steps)
        if _uses(step, "docker/build-push-action")
        and "," in str(_with(step).get("platforms", ""))
    ]
    assert len(pushes) == 1, f"expected one multi-arch build, found {len(pushes)}"
    return pushes[0]


def _pushed_archs(steps: list[dict[str, Any]]) -> list[str]:
    platforms = str(_with(steps[_push_index(steps)])["platforms"]).split(",")
    archs = [p.strip().removeprefix("linux/") for p in platforms]
    assert len(archs) > 1, "expected a multi-arch push"
    return archs


def _digest_ref(arch: str) -> str:
    return f"${{{{ env.IMAGE_NAME }}}}@${{{{ steps.platforms.outputs.{arch} }}}}"


def _trivy_steps(steps: list[dict[str, Any]], exit_code: str) -> list[int]:
    return [
        i
        for i, step in enumerate(steps)
        if _uses(step, "aquasecurity/trivy-action")
        and str(_with(step).get("exit-code")) == exit_code
    ]


def _run_index(steps: list[dict[str, Any]], fragment: str) -> int:
    found = [i for i, s in enumerate(steps) if fragment in str(s.get("run", ""))]
    assert len(found) == 1, f"expected one step running {fragment!r}, found {found}"
    return found[0]


# ---------------------------------------------------------------------------
# The Trivy action is pinned to a release tag's commit
# ---------------------------------------------------------------------------


def test_trivy_action_is_pinned_to_a_release_tag_commit() -> None:
    pins: set[tuple[str, str]] = set()
    for workflow in (CI_YAML, DOCKER_PUBLISH_YAML):
        lines = [
            line
            for line in workflow.read_text(encoding="utf-8").splitlines()
            if "aquasecurity/trivy-action" in line
        ]
        assert lines, f"{workflow.name} runs no Trivy step"
        for line in lines:
            match = _TRIVY_PIN.match(line)
            assert match, (
                f"{workflow.name}: {line.strip()!r} is not a full-SHA pin "
                "with its release tag as the comment"
            )
            pins.add((match["sha"], match["tag"]))
    assert len(pins) == 1, f"every Trivy step must use the same release: {pins}"


def test_every_trivy_step_names_the_same_scanner_version() -> None:
    versions = set()
    for workflow in (CI_YAML, DOCKER_PUBLISH_YAML):
        data = yaml.safe_load(workflow.read_text(encoding="utf-8"))
        for job in data["jobs"].values():
            for step in job.get("steps", []):
                if _uses(step, "aquasecurity/trivy-action"):
                    versions.add(_with(step).get("version"))
    assert len(versions) == 1 and None not in versions, (
        f"each Trivy step must pin the same scanner binary: {versions}"
    )


def test_dependabot_tracks_the_workflow_actions() -> None:
    config = yaml.safe_load(DEPENDABOT_YML.read_text(encoding="utf-8"))
    actions = [
        u
        for u in config["updates"]
        if u["package-ecosystem"] == "github-actions" and u["directory"] == "/"
    ]
    assert len(actions) == 1, "Dependabot must follow the pinned workflow actions"


# ---------------------------------------------------------------------------
# Push by digest; no separately built scan image
# ---------------------------------------------------------------------------


def test_the_release_build_pushes_by_digest_with_no_tag() -> None:
    steps = _steps()
    push = _with(steps[_push_index(steps)])
    outputs = str(push.get("outputs", ""))
    assert "push-by-digest=true" in outputs
    assert f"push=${{{{ {RELEASE_ONLY} }}}}" in outputs, (
        "only a release pushes; a workflow_dispatch run pushes nothing"
    )
    assert "tags" not in push and "push" not in push, (
        "the build must not tag or push on its own: tags come after the scan"
    )
    assert steps[_push_index(steps)].get("id") == "build-push"


def test_no_image_is_built_only_to_be_scanned() -> None:
    builds = [s for s in _steps() if _uses(s, "docker/build-push-action")]
    assert len(builds) == 1, (
        "a second build would put a different image under the scan than the one pushed"
    )
    assert not _with(builds[0]).get("load")


def test_the_platform_digests_are_read_from_the_pushed_index() -> None:
    steps = _steps()
    resolve = next(s for s in steps if s.get("id") == "platforms")
    ref = str((resolve.get("env") or {}).get("INDEX_REF", ""))
    assert ref == "${{ env.IMAGE_NAME }}@${{ steps.build-push.outputs.digest }}"
    run = str(resolve["run"])
    assert 'imagetools inspect --raw "$INDEX_REF"' in run
    assert "length == 1" in run, "exactly one manifest per platform must match"
    for arch in _pushed_archs(steps):
        assert arch in run, f"linux/{arch} is pushed but its digest is never read"


# ---------------------------------------------------------------------------
# Scan, report and SBOM on each pushed platform digest
# ---------------------------------------------------------------------------


def test_every_pushed_platform_digest_is_scanned_reported_and_inventoried() -> None:
    steps = _steps()
    for arch in _pushed_archs(steps):
        ref = _digest_ref(arch)
        blocking = [
            steps[i]
            for i in _trivy_steps(steps, "1")
            if _with(steps[i])["image-ref"] == ref
        ]
        assert len(blocking) == 1, f"no blocking Trivy scan of the pushed linux/{arch}"
        severity = str(_with(blocking[0]).get("severity", ""))
        assert "CRITICAL" in severity and "HIGH" in severity
        reports = [
            steps[i]
            for i in _trivy_steps(steps, "0")
            if _with(steps[i])["image-ref"] == ref
        ]
        assert len(reports) == 1 and _with(reports[0]).get("format") == "json"
        assert arch in str(_with(reports[0]).get("output", ""))
        for trivy in (*blocking, *reports):
            assert (trivy.get("env") or {}).get("TRIVY_IMAGE_SRC") == "remote", (
                "Trivy must read the registry, not a local image"
            )
        sboms = [
            s
            for s in steps
            if _uses(s, "anchore/sbom-action") and _with(s).get("image") == ref
        ]
        assert len(sboms) == 1, f"no SBOM of the pushed linux/{arch}"
        assert _with(sboms[0]).get("format") == "spdx-json"
        assert arch in str(_with(sboms[0]).get("output-file", ""))
        assert (sboms[0].get("env") or {}).get(
            "SYFT_SOURCE_IMAGE_DEFAULT_PULL_SOURCE"
        ) == "registry"


def test_every_trivy_and_sbom_step_reads_a_pushed_digest() -> None:
    refs = {_digest_ref(arch) for arch in _pushed_archs(_steps())}
    for step in _steps():
        if _uses(step, "aquasecurity/trivy-action"):
            assert _with(step).get("image-ref") in refs, step.get("name")
        if _uses(step, "anchore/sbom-action"):
            assert _with(step).get("image") in refs, step.get("name")


# ---------------------------------------------------------------------------
# Order: push, scan, sign, tag. A failing scan leaves the digest untagged.
# ---------------------------------------------------------------------------


def test_the_scans_come_between_the_push_and_the_signature_and_tags() -> None:
    steps = _steps()
    push = _push_index(steps)
    resolve = next(i for i, s in enumerate(steps) if s.get("id") == "platforms")
    scans = _trivy_steps(steps, "1")
    sign = _run_index(steps, "cosign sign")
    tag = _run_index(steps, "imagetools create")
    assert push < resolve < min(scans)
    assert max(scans) < sign < tag, (
        "the digest is signed and tagged only after every blocking scan"
    )
    sboms = [i for i, s in enumerate(steps) if _uses(s, "anchore/sbom-action")]
    assert resolve < min(sboms) and max(sboms) < tag


def test_only_the_tag_step_names_the_release_tags() -> None:
    steps = _steps()
    tag = _run_index(steps, "imagetools create")
    users = [
        i for i, s in enumerate(steps) if "steps.meta.outputs.tags" in yaml.safe_dump(s)
    ]
    assert users == [tag]
    env = steps[tag].get("env") or {}
    assert env.get("DIGEST") == "${{ steps.build-push.outputs.digest }}"
    run = str(steps[tag]["run"])
    assert '"${IMAGE_NAME}@${DIGEST}"' in run
    assert '!= "$DIGEST"' in run and "exit 1" in run, (
        "a tag that names another digest than the scanned one fails the release"
    )


def test_a_failing_scan_cannot_be_stepped_over() -> None:
    steps = _steps()
    first_scan = min(_trivy_steps(steps, "1"))
    for step in steps:
        assert not step.get("continue-on-error"), step.get("name")
    for step in steps[first_scan:]:
        condition = str(step.get("if", ""))
        assert "always()" not in condition and "failure()" not in condition, (
            f"{step.get('name')!r} would run after a failed scan"
        )


def test_every_step_after_the_push_runs_on_a_release_only() -> None:
    steps = _steps()
    for step in steps[_push_index(steps) + 1 :]:
        assert step.get("if") == RELEASE_ONLY, (
            f"{step.get('name')!r} must run on a release only: a "
            "workflow_dispatch run pushes nothing to scan, sign or tag"
        )
