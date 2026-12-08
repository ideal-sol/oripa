"""Administrator-only first enrollment of one published OLD Test contract."""
import argparse
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

# Isolated interpreter, trusted installed code only. Git payloads remain data.
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/ops"))
sys.path.insert(0, str(ROOT))
import old_test_host as host
import old_test_simple as simple
import old_test_storefront_host as storefront
from old_test_simple_source import require
from scripts.ci import openapi_contract_gate as openapi
from scripts.release import storefront_contract_artifact as artifact

EVIDENCE = Path("/var/lib/oripa-v2-evidence")
LEDGER = artifact.GOVERNANCE_PATH


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def git(repo, *args):
    return subprocess.check_output(["/usr/bin/git", "--no-replace-objects", "-C", str(repo), *args],
                                   stderr=subprocess.DEVNULL)


def merged(repo, revision):
    require(simple.SHA.fullmatch(revision), "invalid_commit")
    git(repo, "merge-base", "--is-ancestor", revision, "refs/remotes/origin/main")


def blob(repo, revision, path):
    return git(repo, "show", f"{revision}:{path}")


def released(history, digest):
    matches = [row for row in history if row["manifest_sha256"] == digest]
    require(len(matches) == 1 and matches[0]["handoff_status"] == "released", "contract_not_released")
    artifact.validate_immutable_release(matches[0])
    return matches[0]


def publication(document, row, ledger_sha, repo):
    """Reuse the publication workflow's protected exact-ID readback and extracted bundle."""
    version = row["bundle_version"]
    _, sequence = artifact.alpha_identity(version)
    directory = EVIDENCE / f"REL-{sequence:03d}"
    def record(name):
        return json.loads(host.checked_file(directory / name))

    merge = record("merge.json")
    merged(repo, merge["merge_sha"])
    require(merge["merged"] is True and merge["method"] == "squash", "unmerged_contract_ledger")
    git(repo, "merge-base", "--is-ancestor", merge["merge_sha"], ledger_sha)
    _, latest_number = artifact.alpha_identity(document["latest_immutable"]["bundle_version"])
    ledger_receipt = json.loads(host.checked_file(EVIDENCE / f"REL-{latest_number:03d}" / "merge.json"))
    require(ledger_receipt["merge_sha"] == ledger_sha and ledger_receipt["merged"] is True
            and ledger_receipt["method"] == "squash", "ledger_commit_not_reconciled")
    original = json.loads(blob(repo, merge["merge_sha"], LEDGER))
    require(original["latest_immutable"] == row, "publication_ledger_mismatch")
    pub = row["publication"]
    run, meta, receipt = record("publication-run.json"), record("artifact.json"), record("readback.json")
    source = row["source_commit"]
    require(run["repository"]["full_name"] == simple.PLATFORM and run["head_branch"] == "main"
            and run["head_sha"] == source and run["event"] == "workflow_dispatch"
            and run["path"] == ".github/workflows/storefront-contract-artifact-publish.yml"
            and run["conclusion"] == "success" and run["status"] == "completed"
            and run["run_attempt"] == pub["workflow_run_attempt"]
            and run["id"] == pub["workflow_run_id"] == meta["workflow_run"]["id"]
            and meta["workflow_run"]["head_sha"] == source
            and meta["workflow_run"]["head_branch"] == "main"
            and meta["workflow_run"]["head_repository_id"] == meta["workflow_run"]["repository_id"] == run["repository"]["id"]
            and meta["id"] == pub["artifact_id"] and meta["name"] == pub["artifact_name"]
            and meta["digest"] == pub["github_digest"], "publication_identity_mismatch")
    expected = dict(source_commit=source, artifact_version=version, artifact_name=meta["name"],
                    manifest_sha256=row["manifest_sha256"], outer_sha256=meta["digest"][7:],
                    sha256sums_sha256=pub["sha256sums_sha256"], public_openapi_sha256=row["public_openapi"]["sha256"],
                    client_sha256=row["packages"]["@oripa/storefront-client"]["sha256"],
                    testkit_sha256=row["packages"]["@oripa/storefront-testkit"]["sha256"])
    require(int(receipt["artifact_id"]) == meta["id"] and int(receipt["workflow_run_id"]) == run["id"]
            and all(receipt.get(k) == v for k, v in expected.items()), "readback_mismatch")
    bundle = directory / ("storefront-contract-" + version)
    simple.trusted(bundle, directory=True)
    for path in bundle.iterdir():
        simple.trusted(path)
    require(artifact.sha256_file(bundle / "artifact-manifest.json") == row["manifest_sha256"]
            and artifact.sha256_file(bundle / "SHA256SUMS") == pub["sha256sums_sha256"], "bundle_digest_changed")
    # The existing verifier accepts a repository ledger. Project only the selected released record.
    history = document["immutable_history"]
    projection = dict(document, candidate=None, latest_immutable=row, immutable_history=history[:history.index(row)+1])
    with tempfile.TemporaryDirectory() as scratch:
        ledger = Path(scratch) / LEDGER
        ledger.parent.mkdir()
        ledger.write_text(json.dumps(projection))
        artifact.verify_manifest(Path(scratch), bundle)
    public = json.loads((bundle / "public.openapi.json").read_bytes())
    require(public["info"]["version"] == row["public_openapi"]["version"]
            and len(list(openapi.iter_operations(public))) == row["public_openapi"]["operation_count"],
            "public_operation_inventory_changed")
    return ledger_receipt["number"]


def storefront_contract(repo, source, history):
    merged(repo, source)
    package = json.loads(blob(repo, source, "package.json"))
    lock = blob(repo, source, "pnpm-lock.yaml").decode()
    # Match the root importer and the package resolution, not a transitive dependency or comment.
    importer = re.fullmatch(r"(?s).*?\nimporters:\n\n  \.:\n(.*?)(?=\n(?:  \S|\S)).*", lock)
    require(importer, "unsupported_storefront_lockfile")
    selected = None
    for short in ("storefront-client", "storefront-testkit", "site-schema"):
        name = "@oripa/" + short
        pins = [package.get(group, {})[name] for group in ("dependencies", "devDependencies")
                if name in package.get(group, {})]
        require(len(pins) == 1 and re.fullmatch(r"file:vendor/oripa/[A-Za-z0-9_-]+/oripa-"
                + short + r"-[0-9A-Za-z.-]+\.tgz", pins[0]), "invalid_vendored_pin")
        pin = pins[0]
        entry = (f"      '{name}':\n        specifier: {pin}\n        version: {pin}\n")
        require(importer[1].count(f"      '{name}':\n") == 1 and entry in importer[1] + "\n",
                "importer_pin_mismatch")
        path = Path(pin[5:])
        raw = blob(repo, source, path)
        integrity = base64.b64encode(hashlib.sha512(raw).digest()).decode()
        stanza = f"  '{name}@{pin}':\n    resolution: {{integrity: sha512-{integrity}, tarball: {pin}}}"
        require(lock.count(stanza) == 1, "lockfile_integrity_mismatch")
        if short != "site-schema":
            row = released(history, sha(blob(repo, source, path.parent / "artifact-manifest.json")))
            require(selected is None or row == selected, "vendored_contract_mismatch")
            selected = row
        info = selected["packages"][name]
        require(info["sha256"] == sha(raw) and path.name == f"oripa-{short}-{info['version']}.tgz",
                "vendored_package_mismatch")
    return selected


def compatible(provider, consumer, repo, history):
    provider_sha = sha(provider)
    digest = consumer["public_openapi"]["sha256"]
    if provider_sha == digest:
        return
    require(any(entry.get("handoff_status") == "released"
                and entry.get("public_openapi", {}).get("sha256") == provider_sha for entry in history),
            "provider_public_proof_missing")
    previous = blob(repo, consumer["source_commit"], artifact.PUBLIC_OPENAPI_PATH)
    require(sha(previous) == digest, "consumer_public_proof_missing")
    old, new = json.loads(previous), json.loads(provider)
    # The shared comparator covers operation IDs and schemas. For existing
    # routes also require unchanged wire definitions (parameters, bodies, etc.).
    routes_match = all(all(new.get("paths", {}).get(path, {}).get(key) == value
                           for key, value in definition.items())
                       for path, definition in old.get("paths", {}).items())
    def without(mapping, *keys):
        return {key: value for key, value in mapping.items() if key not in keys}
    require(without(old, "paths", "info", "components") == without(new, "paths", "info", "components")
            and without(old["components"], "schemas") == without(new["components"], "schemas")
            and routes_match and not openapi.breaking_changes(old, new), "incompatible_public_contract")
    # The ordinary compatibility evidence covers additive changes. Fail closed
    # on unclassified constraints, even if the shared comparator has no rule for them.
    for name, earlier in old["components"]["schemas"].items():
        later = new["components"]["schemas"][name]
        require(without(earlier, "properties") == without(later, "properties")
                and all(later.get("properties", {}).get(k) == v for k, v in earlier.get("properties", {}).items()),
                "schema_change_requires_compatibility_review")


def verify_selection(settings, selection, document, row):
    platform, site, ledger_sha, _, order = selection
    repo = Path(settings["database"]["source_repository"])
    sf_repo = Path(settings["storefront"]["repository"])
    api = host.container(settings, "api")
    require(api["State"]["Running"], "api_runtime_unavailable")
    current = api["Config"]["Labels"]["org.opencontainers.image.revision"]
    _, release, _ = storefront.live(settings["storefront"])
    live = json.loads(host.checked_file(release / "artifact-manifest.json"))
    history = document["immutable_history"]
    active = storefront_contract(sf_repo, live["source_sha"], history)
    require(live["contract"] == "sha256:" + active["manifest_sha256"], "runtime_contract_changed")
    merged(repo, current)
    merged(repo, platform)
    target_api = blob(repo, platform, artifact.PUBLIC_OPENAPI_PATH)
    target_sf = storefront_contract(sf_repo, site, history) if site else active
    # A selected bundle must be required by a target. Platform source carries its release or pending candidate.
    platform_doc = artifact.validate_governance(json.loads(blob(repo, platform, LEDGER)))
    platform_version = (platform_doc["candidate"] or platform_doc["latest_immutable"])["bundle_version"]
    if not (site and target_sf == row):
        git(repo, "merge-base", "--is-ancestor", row["source_commit"], platform)
        require(platform_version == row["bundle_version"] and sha(target_api) == row["public_openapi"]["sha256"],
                "contract_not_required_by_sources")
    if order == "storefront-first":
        require(site, "storefront_source_required")
        compatible(blob(repo, current, artifact.PUBLIC_OPENAPI_PATH), target_sf, repo, history)
    else:
        compatible(target_api, active, repo, history)
    compatible(target_api, target_sf, repo, history)
    return publication(document, row, ledger_sha, repo)


def sync_directory(path):
    fd = os.open(path, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace(path, raw):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stage:
        try:
            stage.write(raw)
            stage.flush()
            os.fsync(stage.fileno())
        except BaseException:
            Path(stage.name).unlink()
            raise
    os.replace(stage.name, path)
    sync_directory(path.parent)


def apply_registration(paths, intent, transaction):
    """The bindings file is the existing executor's required entry condition.

    Withdraw it durably before changing either dependent file. Publish it last.
    A killed process leaves a fixed root-only redo record, including exact bytes.
    """
    payload = {key: value.encode() for key, value in transaction["after"].items()}
    require(all(host.checked_file(path, True) == transaction["original"][key].encode()
                for key, path in paths.items()), "registration_race")
    binding = paths["bindings"]
    binding.unlink()
    sync_directory(binding.parent)
    for key in ("ledger", "adoption", "bindings"):
        if key == "bindings" or payload[key] != transaction["original"][key].encode():
            replace(paths[key], payload[key])
        require(host.checked_file(paths[key], True) == payload[key], "registration_readback_failed")
    intent.unlink()
    sync_directory(intent.parent)


def recover(paths, intent, selection):
    record = json.loads(host.checked_file(intent, True))
    require(record["selection"] == list(selection), "resume_original_enrollment")
    old_registry = sha(record["original"]["bindings"].encode())
    backup = simple.SESSIONS / ("before-contract-" + selection[3][7:] + "-" + old_registry + ".json")
    require(json.loads(host.checked_file(backup, True)) == record["original"], "contract_backup_changed")
    for state in ("original", "after"):
        saved = record[state]
        current = json.loads(saved["adoption"])["current_adoption"]
        require(current["registry_sha256"] == "sha256:" + sha(saved["bindings"].encode())
                and current["contract_enrollment"]["ledger_sha256"] == sha(saved["ledger"].encode()),
                "inconsistent_recovery_record")
    original_binding = json.loads(record["original"]["bindings"])
    require(original_binding["environment"] == "old-test"
            and original_binding["site"]["machine"] == sha(Path("/etc/machine-id").read_bytes()),
            "wrong_recovery_environment")
    # Restore before rechecking current runtime and open plans. Each allowed state
    # is a byte-for-byte image of this transaction; never overwrite another change.
    for key, path in paths.items():
        current = host.checked_file(path, True) if path.exists() else None
        allowed = [record["original"][key].encode(), record["after"][key].encode()]
        require(current in allowed or (key == "bindings" and current is None), "unexpected_recovery_state")
    binding = paths["bindings"]
    if binding.exists():
        state = "after" if binding.read_bytes() == record["after"]["bindings"].encode() else "original"
        require(all(host.checked_file(path, True) == record[state][key].encode() for key, path in paths.items()),
                "inconsistent_published_registration")
    else:
        for key in ("ledger", "adoption", "bindings"):
            raw = record["original"][key].encode()
            replace(paths[key], raw)
            require(host.checked_file(paths[key], True) == raw, "recovery_readback_failed")
    intent.unlink()
    sync_directory(intent.parent)


def idle(registry_sha):
    simple.canonical_idle("contract-enrollment")  # cannot own an uppercase release session's fence
    require(not simple.BINDINGS.with_name("registry-continuation.json").exists(), "registry_continuation_active")
    # A prepare can hold only its session directory while collecting remote inputs.
    # Observe those locks without taking them out of the executor's lock order.
    directories = {p.stat().st_ino for p in simple.SESSIONS.iterdir() if simple.SESSION.fullmatch(p.name)
                   and p.is_dir() and p.stat().st_dev == simple.SESSIONS.stat().st_dev}
    device = simple.SESSIONS.stat().st_dev
    for line in Path("/proc/locks").read_text().splitlines():
        fields = line.split()
        if len(fields) >= 6 and fields[1] == "FLOCK":
            major, minor, inode = fields[5].split(":")
            require((int(major, 16), int(minor, 16)) != (os.major(device), os.minor(device))
                    or int(inode) not in directories, "active_enrollment_session")
    for path in simple.SESSIONS.glob("*/plan.json"):
        plan = json.loads(host.checked_file(path, True))
        journal_path = path.with_name("journal.json")
        journal = json.loads(host.checked_file(journal_path, True)) if journal_path.exists() else {}
        if registry_sha in (plan.get("site_policy"), journal.get("accepted_registry")):
            require(journal.get("plan") == simple.digest(plan)
                    and journal.get("terminal") in ("PASS", "Technical PASS"), "finish_or_reconcile_existing_plan")


def enroll(selection):
    platform, site, ledger_sha, digest, order = selection
    require(simple.SHA.fullmatch(platform) and (site is None or simple.SHA.fullmatch(site))
            and simple.SHA.fullmatch(ledger_sha) and simple.DIGEST.fullmatch(digest)
            and order in ("platform-first", "storefront-first"), "invalid_enrollment_selection")
    paths = dict(ledger=simple.ROOT / LEDGER, bindings=simple.BINDINGS, adoption=simple.SESSIONS / "adoption.json")
    intent = simple.SESSIONS / ".contract-enrollment.json"
    with simple.runtime_lock(simple.SESSIONS, session_directory=True), simple.runtime_lock() as guard:
        if intent.exists():
            simple.canonical_idle()
            guard()
            recover(paths, intent, selection)
        before = {key: host.checked_file(path, True) for key, path in paths.items()}
        bindings, adoption = json.loads(before["bindings"]), json.loads(before["adoption"])
        settings = bindings["site"]
        current = adoption["current_adoption"]
        old_hash = "sha256:" + sha(before["bindings"])
        require(bindings["environment"] == "old-test"
                and settings["machine"] == sha(Path("/etc/machine-id").read_bytes())
                and current["registry_sha256"] == old_hash
                and current["contract_enrollment"]["ledger_sha256"] == sha(before["ledger"]),
                "invalid_registration_baseline")
        old = artifact.validate_governance(json.loads(before["ledger"]))
        contracts = settings["contracts"]
        require(len(contracts) == len(set(contracts)), "duplicate_contract_registration")
        for registered in contracts:
            require(simple.DIGEST.fullmatch(registered), "invalid_registered_digest")
            released(old["immutable_history"], registered[7:])
        if digest in contracts:
            return "already registered"
        idle(old_hash)
        repo = Path(settings["database"]["source_repository"])
        merged(repo, ledger_sha)
        ledger = blob(repo, ledger_sha, LEDGER)
        document = artifact.validate_governance(json.loads(ledger))
        history = document["immutable_history"]
        require(history[:len(old["immutable_history"])] == old["immutable_history"], "immutable_history_changed")
        row = released(history, digest[7:])
        number = verify_selection(settings, selection, document, row)
        adoption["ordinary_adoption_history"].append(copy.deepcopy(current))
        contracts.append(digest)
        registry = json.dumps(bindings, sort_keys=True)
        current.update(registry_sha256="sha256:" + sha(registry.encode()), contract_enrollment=dict(
            pr=number, source=ledger_sha, artifact_id=row["publication"]["artifact_id"],
            publication_run=row["publication"]["workflow_run_id"], platform_source=platform,
            storefront_source=site, order=order, contract_manifest=digest, ledger_sha256=sha(ledger)))
        transaction = dict(selection=list(selection), original={k: v.decode() for k, v in before.items()},
                           after=dict(ledger=ledger.decode(), adoption=json.dumps(adoption, sort_keys=True),
                                      bindings=registry))
        guard()
        idle(old_hash)
        backup = simple.SESSIONS / ("before-contract-" + digest[7:] + "-" + old_hash[7:] + ".json")
        if not backup.exists():
            simple.persist(backup, transaction["original"])
        require(json.loads(host.checked_file(backup, True)) == transaction["original"], "contract_backup_changed")
        simple.persist(intent, transaction)
        apply_registration(paths, intent, transaction)
        return "registered"


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--platform-source", required=True)
    parser.add_argument("--storefront-source")
    parser.add_argument("--ledger-source", required=True)
    parser.add_argument("--contract", required=True)
    parser.add_argument("--order", choices=("platform-first", "storefront-first"), required=True)
    args = parser.parse_args()
    require(os.geteuid() == 0 and sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
            and ROOT == Path("/usr/local/lib/oripa-old-test-simple")
            and os.environ.get("DOCKER_HOST") == "unix:///var/run/docker.sock" and not os.environ.get("DOCKER_CONTEXT"),
            "installed_administrator_required")
    for path in (ROOT, simple.BINDINGS.parent, simple.SESSIONS):
        for parent in (path, *path.parents):
            simple.trusted(parent, directory=True)
    print(enroll((args.platform_source, args.storefront_source, args.ledger_source, args.contract, args.order)))


if __name__ == "__main__":
    main()
