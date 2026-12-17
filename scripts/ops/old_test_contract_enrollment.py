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
import old_test_fenced_release as fence
import old_test_simple as simple
import old_test_storefront_host as storefront
from old_test_simple_source import require
from scripts.ci import openapi_contract_gate as openapi
from scripts.release import storefront_contract_artifact as artifact

EVIDENCE = Path("/var/lib/oripa-v2-evidence")
LEDGER = artifact.GOVERNANCE_PATH
RETRY_STOREFRONT = "c4a25bab8996e2d123cfcf0caac608f7a5935ade"
PUBLIC_53 = "99e9bea0900edd062cea1a1017274002357ca73dfddc104f419585bb49817cc6"
PUBLIC_54 = "7bbc4a3a04f144bf00959709230151195230379e406e63e7a0c3bb76df7eb5bd"
BUNDLE_59 = "be9e4becf58e858c3570fe1065d7a3f1cf93fed5e7c453a3d444da1f30fdda85"
BUNDLE_60 = "3ed4d1a9479176fd326871ad9da14ccbd72d5373e4ff6e32f6c1ec6a993e7dea"
BUNDLE_62 = "8f77ff7129b2768328ad00974a5445306817a3d0bd3c1e3eb712b978dfd61d5a"
PRE_CHARGE_SITE = "0eba9f4b847c13e4877f722fcaa3064ce478f526"
CHARGE_LEDGER = "7e4ba29f7a5ef3734b151f59e07f3135792dbcba"
PUBLIC_57 = "1d92a0d0b558ecfc6d552c4da7783408f00bfc7f9532061c59865c6fd1f99c54"
GRADE_PLATFORM = "9a45b122141d34c70b0347ec81ea639d2e3a0095"
GRADE_STOREFRONT = "62d1ddf93ba8151a015ed8ab0748556164be7444"
PRE_GRADE_STOREFRONT = "5a3222e7b3ab9d61c6af1e470d1d173934b15ae8"
FAILED_SF296 = "OLDTEST-SF296-20261211"
ACCEPTED_SF296 = "OLDTEST-SF296-R2-20261211"
DENIED_ADD5 = "OLDTEST-ADD5-FULL-20261214"
DENIED_CHARGE = "OLDTEST-CHARGE-ORIPA-20261217"
DENIED_CHARGE_PLAN = "sha256:c4600da4acc1c1a36355d9758fdf4a3dd17f5dd53904285f7d7c3d5a273df43b"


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


def merge_receipt(number):
    directory = EVIDENCE / f"REL-{number:03d}"
    receipts = []
    for name in ("merge.json", "ledger-merge.json"):
        try:
            raw = host.checked_file(directory / name)
        except FileNotFoundError:
            continue
        receipt = json.loads(raw)
        require(receipt["merged"] is True and receipt["method"] == "squash"
                and simple.SHA.fullmatch(receipt["merge_sha"])
                and type(receipt["number"]) is int and receipt["number"] > 0, "unmerged_contract_ledger")
        receipts.append(receipt)
    require(receipts and len({(r["merge_sha"], r["number"]) for r in receipts}) == 1,
            "missing_or_conflicting_ledger_receipt")
    return receipts[0]


def publication(document, row, ledger_sha, repo):
    """Reuse the publication workflow's protected exact-ID readback and extracted bundle."""
    version = row["bundle_version"]
    _, sequence = artifact.alpha_identity(version)
    directory = EVIDENCE / f"REL-{sequence:03d}"
    def record(name):
        return json.loads(host.checked_file(directory / name))

    merge = merge_receipt(sequence)
    merged(repo, merge["merge_sha"])
    git(repo, "merge-base", "--is-ancestor", merge["merge_sha"], ledger_sha)
    _, latest_number = artifact.alpha_identity(document["latest_immutable"]["bundle_version"])
    ledger_receipt = merge if latest_number == sequence else merge_receipt(latest_number)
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


def verify_retry_page(settings, live):
    require(live["source_sha"] == RETRY_STOREFRONT and live["contract"] == "sha256:" + BUNDLE_59,
            "retry_storefront_identity_mismatch")
    # Use the completed ordinary release plan with the existing pinned proxy,
    # process, listener, admitted manifest, and build identity reader.
    for path in simple.SESSIONS.glob("*/plan.json"):
        plan = json.loads(host.checked_file(path, True))
        if (plan.get("sources", {}).get(storefront.SITE) != {"pr": 284, "sha": RETRY_STOREFRONT}
                or "storefront" not in plan["targets"] or plan["contract"] != live["contract"]):
            continue
        journal_path = path.with_name("journal.json")
        if not journal_path.exists():
            continue
        journal = json.loads(host.checked_file(journal_path, True))
        if (journal.get("plan") == simple.digest(plan) and journal.get("terminal") == "Technical PASS"
                and journal.get("results", {}).get("storefront") == "PASS"):
            break
    else:
        raise simple.Hold("accepted_retry_storefront_required")
    route = host.pinned(settings["routes"])["route"](plan, "storefront", None, lambda: None)
    require(route.get("proxy_route") is True and route.get("listener_owned") is True,
            "retry_storefront_listener_mismatch")
    response = host.run(["/usr/bin/curl", "--disable", "--silent", "--noproxy", "*", "--max-time", "10",
                         "--max-filesize", "4194304", "--write-out", "\\n%{http_code} %{content_type}",
                         "http://127.0.0.1:3241/line-link/retry"])
    page, status = response.rsplit(b"\n", 1)
    require(status.split(b";")[0] == b"200 text/html"
            and "LINE連携を完了できませんでした".encode() in page
            and "このブラウザでログインし、もう一度LINE連携をお試しください。".encode() in page,
            "retry_guidance_unavailable")


def verify_draw_projection(old, new):
    # The caller binds both complete published documents. Project only the
    # fields used by the reviewed release, then compare the entire document.
    expected = copy.deepcopy(old)
    expected["info"]["version"] = "2.0.0-alpha.56"
    expected["x-oripa-draw-prize-display"] = {
        "change_id": "GRADEATDRAW-20261214", "grade_label": "draw_time", "name": "currently_corrected",
    }
    for schema, prop in (("GachaLineupPrize", "grade_label"), ("GachaDetail", "effect_series"),
                         ("DrawPrizeReference", "grade_label")):
        properties = expected["components"]["schemas"][schema]["properties"]
        require(prop not in properties, "grade_property_already_present")
        properties[prop] = new["components"]["schemas"][schema]["properties"][prop]
    for schema, prop in (("DrawPrizeReference", "name"), ("DrawResponse", "results")):
        expected["components"]["schemas"][schema]["properties"][prop]["description"] = (
            new["components"]["schemas"][schema]["properties"][prop]["description"])
    require(expected == new, "unreviewed_draw_contract_difference")


def verify_charge_projection(old, new):
    # Both full published byte digests are checked before projection.
    expected = copy.deepcopy(old)
    expected["info"]["version"] = "2.0.0-alpha.57"
    schemas = expected["components"]["schemas"]
    for name, after, value in (
        ("DrawProblemCode", "GACHA_PURCHASE_AMOUNT_NOT_ELIGIBLE", "GACHA_PURCHASE_RIGHT_INSUFFICIENT"),
        ("GachaPresentationReason", "purchase_amount_not_eligible", "purchase_right_insufficient"),
    ):
        values = schemas[name]["enum"]
        values.insert(values.index(after) + 1, value)
    public = {"$ref": "#/components/schemas/PublicGachaPurchaseRight"}
    member = {"$ref": "#/components/schemas/MemberGachaPurchaseRight"}
    detail = schemas["GachaDetail"]["properties"]["presentation"]["properties"]
    detail["purchase_right"] = {"oneOf": [public, {"type": "null"}]}
    schemas["GachaPresentationState"]["properties"]["purchase_right"] = {
        "oneOf": [public, member, {"type": "null"}]}
    for name in ("PublicGachaPurchaseRight", "MemberGachaPurchaseRight"):
        schemas[name] = new["components"]["schemas"][name]
    require(expected == new, "unreviewed_charge_contract_change")


def compatible(provider, consumer, repo, history, *, verify_intermediate=None, draw_consumer=None, charge_pair=None):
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
    if draw_consumer == PRE_GRADE_STOREFRONT and (digest, provider_sha) == (
            PUBLIC_54, artifact.DRAW_GRADE_PUBLIC_SHA256):
        require(consumer == released(history, BUNDLE_60)
                and released(history, BUNDLE_62)["public_openapi"]["sha256"] == provider_sha,
                "draw_publication_mismatch")
        verify_draw_projection(old, new)
        return
    if verify_intermediate and (digest, provider_sha) == (PUBLIC_53, PUBLIC_54):
        require(consumer == released(history, BUNDLE_59)
                and released(history, BUNDLE_60)["public_openapi"]["sha256"] == provider_sha,
                "callback_publication_mismatch")
        verify_intermediate()
        # Only the exact published byte pair can reach this transformation.
        # Compare the entire operation again below after projecting the two
        # reviewed 303 fields onto the previous document.
        path = "/auth/external/line/callback"
        operation = old["paths"][path]["get"]
        require(operation["operationId"] == "completeLineLogin", "callback_operation_mismatch")
        before = operation["responses"]["303"]
        after = new["paths"][path]["get"]["responses"]["303"]
        schema = before["headers"]["Location"]["schema"]
        require(schema == {"type": "string", "const": "/mypage/line"}, "callback_origin_mismatch")
        del schema["const"]
        schema["enum"] = ["/mypage/line", "/line-link/retry"]
        before["description"] = after["description"]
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
    if charge_pair == (fence.PRE_CHARGE_API, PRE_CHARGE_SITE, fence.CHARGE_API, fence.CHARGE_SITE, CHARGE_LEDGER):
        target = released(history, fence.CHARGE_CONTRACT)
        require(consumer == released(history, BUNDLE_62)
                and digest == artifact.DRAW_GRADE_PUBLIC_SHA256
                and target["source_commit"] == fence.CHARGE_API
                and provider_sha == PUBLIC_57 == target["public_openapi"]["sha256"],
                "charge_publication_mismatch")
        verify_charge_projection(old, new)
        return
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
        proof = None
        if row["manifest_sha256"] == BUNDLE_60 and site and target_sf == row:
            proof = lambda: verify_retry_page(settings, live)
        draw_consumer = None
        if (row["manifest_sha256"] == BUNDLE_62 and target_sf == row and
                platform == ledger_sha == GRADE_PLATFORM and site == GRADE_STOREFRONT):
            draw_consumer = live["source_sha"]
        charge_pair = None
        if row["manifest_sha256"] == fence.CHARGE_CONTRACT and target_sf == row:
            # The publisher remains #780. Only its registered security-only
            # successor with the same public bytes may reuse this projection.
            if platform != fence.CHARGE_API:
                pins = fence.charge_pins(settings, platform)
                require(settings["database"]["writer_fence"]["unfenced_writer_inputs"]["apps/api/composer.lock"] == pins
                        and target_api == blob(repo, fence.CHARGE_API, artifact.PUBLIC_OPENAPI_PATH),
                        "charge_security_source_changed")
            charge_pair = (current, live["source_sha"], fence.CHARGE_API, site, ledger_sha)
        compatible(target_api, active, repo, history, verify_intermediate=proof, draw_consumer=draw_consumer,
                   charge_pair=charge_pair)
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


def retirement_evidence():
    """Reconcile only the failed, build-only predecessor of the accepted PR 296."""
    first, second = (simple.SESSIONS / name for name in (FAILED_SF296, ACCEPTED_SF296))
    def read(path):
        return json.loads(host.checked_file(path, True))
    plan, successor = (read(folder / "plan.json") for folder in (first, second))
    failed, passed = (read(folder / "journal.json") for folder in (first, second))
    progress = read(first / "storefront-build-progress.json")
    evidence = EVIDENCE / FAILED_SF296
    status = json.loads(host.checked_file(evidence / "resume-final-status.json"))
    log = host.checked_file(evidence / "build-unit-result.txt").decode()
    match = re.search(r"^(run-u[0-9]+\.service): Failed with result 'timeout'\.$", log, re.M)
    require(match and f"{match[1]}: Service reached runtime time limit. Stopping." in log,
            "failed_build_unit_unconfirmed")
    source = {storefront.SITE: {"pr": 296, "sha": PRE_GRADE_STOREFRONT}}
    original, accepted = simple.digest(plan), simple.digest(successor)
    require(plan["environment"] == "old-test" and plan["session"] == FAILED_SF296
            and successor == dict(plan, session=ACCEPTED_SF296) and plan["sources"] == source
            and plan["targets"] == ["storefront"] and plan["workers"] == {}
            and plan["migration"] == {"files": [], "writers": [], "backup": False}
            and plan["contract"] == "sha256:" + BUNDLE_60, "retirement_plans_changed")
    require(set(failed) == {"plan", "sources", "progress_at", "results", "completed", "assets", "holds", "error"}
            and failed["plan"] == original and failed["results"] == {"storefront": "FAIL"}
            and failed["completed"] == {"prepare-build/storefront": "STARTED"} and failed["assets"] == {}
            and failed["error"]["reason"] == "systemd_run_exit_1" and failed["error"]["step"] == "prepare-build"
            and failed["error"]["target"] == "storefront"
            and progress == {"plan": original, "source": PRE_GRADE_STOREFRONT, "dependencies": True, "building": True},
            "retirement_effect_unknown")
    require(status["result"] == "HOLD" and status["session"] == FAILED_SF296 and status["original_plan"] == original
            and status["journal"] == failed and status["progress"] == progress
            and status["built"] is False and status["release_registered"] is False
            and status["switches"] == status["runtime_activation"] == 0
            and plan["previous"]["storefront"] == "sha256:" + status["current"]["manifest"]
            and status["unit_state"].splitlines() == ["MainPID=0", "ActiveState=inactive", "SubState=dead"],
            "failed_build_effect_unconfirmed")
    asset = passed["assets"]["storefront"]
    health = read(second / "storefront-health.json")
    require(passed["terminal"] == "Technical PASS" and passed["plan"] == accepted
            and passed["completed"] == {"prepare-build/storefront": "PASS", "switch/storefront": "PASS"}
            and passed["results"] == {"storefront": "PASS"} and passed["sources"] == failed["sources"]
            and passed["sources"][storefront.SITE]["source_sha"] == PRE_GRADE_STOREFRONT
            and simple.SHA.fullmatch(passed["sources"][storefront.SITE]["source_tree"])
            and asset["source"] == PRE_GRADE_STOREFRONT and asset["contract"] == plan["contract"]
            and health["result"] == "PASS" and health["binding"]["plan"] == accepted
            and health["binding"]["identity"] == asset["identity"], "retirement_successor_unconfirmed")
    return dict(state="retired-failed-build", session=FAILED_SF296, successor=ACCEPTED_SF296,
                plan=original, successor_plan=accepted, journal=simple.digest(failed), successor_journal=simple.digest(passed),
                failure=simple.digest(status), unit_log=sha(log.encode()), unit=match[1], manifest=asset["identity"])


def retire_failed_build():
    first = simple.SESSIONS / FAILED_SF296
    second = simple.SESSIONS / ACCEPTED_SF296
    with (simple.runtime_lock(first, session_directory=True), simple.runtime_lock(second, session_directory=True),
          simple.runtime_lock(simple.SESSIONS, session_directory=True), simple.runtime_lock() as guard):
        simple.canonical_idle("contract-enrollment")
        receipt = retirement_evidence()
        path = first / "retired-build.json"
        if os.path.lexists(path):
            require(json.loads(host.checked_file(path, True)) == receipt, "retirement_record_changed")
            return "already retired"
        plan = json.loads(host.checked_file(first / "plan.json", True))
        settings = host.config(plan)
        _, release, _ = storefront.live(settings["storefront"])
        raw = host.checked_file(release / "artifact-manifest.json")
        manifest = json.loads(raw)
        require("sha256:" + sha(raw) == receipt["manifest"] and manifest["source_sha"] == PRE_GRADE_STOREFRONT
                and manifest["contract"] == plan["contract"]
                and manifest["git_tree"] == git(Path(settings["storefront"]["repository"]), "rev-parse",
                                                PRE_GRADE_STOREFRONT + "^{tree}").decode().strip()
                == json.loads(host.checked_file(second / "journal.json", True))["sources"][storefront.SITE]["source_tree"],
                "retirement_successor_not_serving")
        unit = receipt["unit"]
        fields = host.run(["/usr/bin/systemctl", "show", unit, "-p", "MainPID", "-p", "ControlGroup",
                           "-p", "ActiveState", "-p", "SubState", "-p", "KillMode"]).decode().splitlines()
        require(set(fields) == {"MainPID=0", "ControlGroup=", "ActiveState=inactive", "SubState=dead",
                                "KillMode=control-group"}
                and not os.path.lexists(Path("/sys/fs/cgroup/system.slice") / unit),
                "failed_build_processes_not_drained")
        guard()
        simple.persist(path, receipt)
        require(json.loads(host.checked_file(path, True)) == receipt, "retirement_readback_failed")
        return "retired failed build"


def denied_add5_evidence():
    return denied_evidence(DENIED_ADD5)


def denied_evidence(session):
    require(session in (DENIED_ADD5, DENIED_CHARGE), "retirement_plans_changed")
    folder = simple.SESSIONS / session
    def read(name):
        return json.loads(host.checked_file(folder / name, True))
    plan, journal, decision = (read(n) for n in ("plan.json", "journal.json", "api-scan-decision.json"))
    require(plan["environment"] == "old-test" and plan["session"] == session, "retirement_plans_changed")
    if session == DENIED_CHARGE:
        require(simple.digest(plan) == DENIED_CHARGE_PLAN, "retirement_plans_changed")
        build = "prepare-build/api+admin"
    else:
        require(plan["targets"] == ["api", "storefront"] and plan["contract"] == "sha256:" + BUNDLE_62
                and plan["sources"] == {simple.PLATFORM: {"pr": 786, "sha": GRADE_PLATFORM},
                                        storefront.SITE: {"pr": 308, "sha": GRADE_STOREFRONT}},
                "retirement_plans_changed")
        build = "prepare-build/api"
    require(set(journal) == {"plan", "sources", "progress_at", "results", "completed", "assets", "holds", "error"}
            and journal["plan"] == simple.digest(plan) and journal["results"] == {"api": "FAIL"}
            and journal["completed"] == {build: "PASS", "prepare-build/storefront": "PASS"}
            and set(journal["assets"]) == set(plan["targets"])
            and journal["error"]["target"] == "api" and journal["error"]["step"] == "prepare-evidence"
            and journal["error"]["reason"] == "fixable_high_critical_findings", "retirement_effect_unknown")
    image = simple.asset(plan, "api", journal["assets"]["api"])
    manifest = simple.asset(plan, "storefront", journal["assets"]["storefront"])
    if session == DENIED_CHARGE:
        simple.asset(plan, "admin", journal["assets"]["admin"])
        require(all(journal["assets"]["api"][k] == journal["assets"]["admin"][k]
                    for k in ("artifact_id", "run_id", "artifact_digest"))
                and decision["selection"]["recipe"] == plan["recipes"]["api"], "retirement_scan_changed")
    require(decision["result"] == "FAIL" and decision["exit_status"] == 42
            and decision["selection"]["image"] == image and decision["selection"]["source"] == plan["sources"][simple.PLATFORM]["sha"]
            and decision["policy"] == ["CRITICAL", "HIGH"], "retirement_scan_changed")
    return dict(state="retired-security-fail", session=session, plan=journal["plan"],
                journal=simple.digest(journal), decision=simple.digest(decision), image=image, manifest=manifest)


def retire_denied(session):
    import old_test_bindings as bindings
    import old_test_image_reports as reports
    import old_test_migration_host as db
    require(session in (DENIED_ADD5, DENIED_CHARGE), "retirement_plans_changed")
    folder = simple.SESSIONS / session
    with (simple.runtime_lock(folder, session_directory=True), simple.runtime_lock(simple.SESSIONS, session_directory=True),
          simple.runtime_lock() as guard):
        simple.canonical_idle("contract-enrollment")
        receipt = denied_evidence(session)
        marker = folder / "retired-build.json"
        if os.path.lexists(marker):
            require(json.loads(host.checked_file(marker, True)) == receipt, "retirement_record_changed")
            return "already retired"
        plan = json.loads(host.checked_file(folder / "plan.json", True))
        settings = host.config(plan)
        decision = json.loads(host.checked_file(folder / "api-scan-decision.json", True))
        report = decision["scan"]
        path = Path(report["path"])
        require(path.parent.parent == simple.SESSIONS / "security" and path.name == "report.json",
                "retirement_scan_changed")
        raw = host.checked_file(path, True)
        api = json.loads(host.checked_file(folder / "journal.json", True))["assets"]["api"]
        require(sha(raw) == report["sha256"] and set(reports.valid_scan(json.loads(raw), api))
                & set(decision["policy"]), "retirement_scan_changed")
        workers, previous, configuration = bindings.snapshot(plan)
        inventory = list(db.files(settings, plan["sources"][simple.PLATFORM]["sha"]))
        count = 1 if session == DENIED_CHARGE else 2
        require(workers == plan["workers"] and previous == plan["previous"] and configuration == plan["configuration"]
                and inventory[-count:] == plan["migration"]["files"]
                and db.ledger(plan, settings) == inventory[:-count], "retirement_host_changed")
        permits = Path(settings["database"]["writer_fence"]["permit_directory"])
        require(all((permits / name).is_file() for name in ("human-open", "deploy-open"))
                and not any(permits.glob("held-*")), "retirement_fence_changed")
        require(storefront.local_asset(plan)["identity"] == receipt["manifest"], "retirement_release_changed")
        guard()
        simple.persist(marker, receipt)
        require(json.loads(host.checked_file(marker, True)) == receipt, "retirement_readback_failed")
        return "retired security-denied session"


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
            marker = path.with_name("retired-build.json")
            if path.parent.name in (DENIED_ADD5, DENIED_CHARGE) and os.path.lexists(marker):
                require(json.loads(host.checked_file(marker, True)) == denied_evidence(path.parent.name),
                        "retirement_record_changed")
                continue
            if path.parent.name == FAILED_SF296 and os.path.lexists(marker):
                require(json.loads(host.checked_file(marker, True)) == retirement_evidence(), "retirement_record_changed")
                continue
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
    denied = {"--retire-denied-add5": DENIED_ADD5, "--retire-denied-charge": DENIED_CHARGE}
    retire = len(sys.argv) == 2 and (sys.argv[1] in denied or sys.argv[1] == "--retire-failed-sf296")
    args = None if retire else parser.parse_args()
    require(os.geteuid() == 0 and sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
            and ROOT == Path("/usr/local/lib/oripa-old-test-simple")
            and os.environ.get("DOCKER_HOST") == "unix:///var/run/docker.sock" and not os.environ.get("DOCKER_CONTEXT"),
            "installed_administrator_required")
    for path in (ROOT, simple.BINDINGS.parent, simple.SESSIONS):
        for parent in (path, *path.parents):
            simple.trusted(parent, directory=True)
    if retire:
        print(retire_denied(denied[sys.argv[1]]) if sys.argv[1] in denied else retire_failed_build())
        return
    print(enroll((args.platform_source, args.storefront_source, args.ledger_source, args.contract, args.order)))


if __name__ == "__main__":
    main()
