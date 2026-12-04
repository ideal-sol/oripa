"""OLD Test static image evidence. Operations still obtain their own fresh runtime receipts."""
import contextlib
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile

import old_test_host as host
import old_test_simple as simple
import old_test_timing as timing
from old_test_simple_source import require
from preview_image_artifact import decompress_archive

SCAN = ("--scanners", "vuln", "--severity", "CRITICAL,HIGH", "--ignore-unfixed")
SBOM = ("--format", "cyclonedx")
COLLECTED = frozenset(("HIGH", "CRITICAL"))
BLOCK = COLLECTED


def database(cache):
    meta = cache / "trivy/db/metadata.json"
    db = meta.with_name("trivy.db")
    if not meta.exists() or not db.exists():
        return None
    m = json.loads(host.checked_file(meta))
    simple.trusted(db)
    stat = db.stat()
    # Trivy emits RFC3339Nano; older installed Python accepts at most microseconds.
    next_update = re.sub(r"\.(\d+)(?=Z|[+-])", lambda part: "." + part[1][:6].ljust(6, "0"), m["NextUpdate"])
    if not stat.st_size or m["Version"] != 2 or datetime.fromisoformat(
            next_update.replace("Z", "+00:00")) <= datetime.now(timezone.utc):
        return None
    return dict(version=m["Version"], updated=m["UpdatedAt"], file=[stat.st_dev, stat.st_ino,
                stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns])


def valid_scan(result, item):
    try:
        meta = result["Metadata"]
        require(result["SchemaVersion"] == 2 and meta["ImageID"] == item["identity"]
                and meta["ImageConfig"]["config"]["Labels"]["org.opencontainers.image.revision"] == item["source"]
                and meta["OS"]["Family"] and isinstance(result["Results"], list) and result["Results"],
                "scan_report_invalid")
        findings = []
        require(any(group.get("Class") == "os-pkgs" and group.get("Type") == meta["OS"]["Family"]
                    and group.get("Target") for group in result["Results"]), "scan_os_result_missing")
        for group in result["Results"]:
            require(isinstance(group, dict), "scan_report_invalid")
            rows = group.get("Vulnerabilities", [])
            require(isinstance(rows, list), "scan_report_invalid")
            for row in rows:
                require(row["VulnerabilityID"] and row["PkgName"] and row["Severity"] in COLLECTED, "scan_report_invalid")
                findings.append(row["Severity"])
        return findings
    except (KeyError, ValueError, TypeError, AttributeError):
        raise simple.Hold("scan_report_invalid") from None


def valid_sbom(report, item):
    props = {p["name"]: p["value"] for p in report["metadata"]["component"]["properties"]}
    require(report["bomFormat"] == "CycloneDX" and report["components"]
            and props["aquasecurity:trivy:ImageID"] == item["identity"]
            and props["aquasecurity:trivy:Labels:org.opencontainers.image.revision"] == item["source"],
            "admin_sbom_identity_invalid")


def read_report(record):
    raw = host.checked_file(Path(record["path"]), True)
    require(hashlib.sha256(raw).hexdigest() == record["sha256"], "cached_report_digest_changed")
    return json.loads(raw)


def archive(folder, item, work, guard):
    target = work / "image.tar"
    bundle = folder / ("artifact-" + str(item["artifact_id"]) + ".zip")
    proof = folder / (item["role"] + "-admitted.json")
    if not bundle.exists():
        for retained in sorted(simple.SESSIONS.glob("*/" + bundle.name)):
            if simple.SESSION.fullmatch(retained.parent.name) and (retained.parent / proof.name).exists():
                bundle, proof = retained, retained.parent / proof.name
                break
    if bundle.exists() and proof.exists():
        with timing.measure("admitted-tar", item["role"]):
            admission = json.loads(host.checked_file(proof, True))
            require(admission["item"] == {k:v for k,v in item.items() if k != "verified_local_identity"},
                    "artifact_tar_admission_changed")
            image, = [x for x in admission["manifest"]["images"] if x["name"] == item["role"]]
            require(image["image_id"] == item["identity"] and Path(image["archive"]).name == image["archive"],
                    "artifact_tar_image_changed")
            simple.trusted(bundle.parent, directory=True, private=True)
            simple.trusted(bundle, private=True)
            compressed = work / "selected.zst"
            guard()
            checksum = hashlib.sha256()
            with zipfile.ZipFile(bundle) as z, z.open(image["archive"]) as stream, compressed.open("xb") as out:
                require(z.getinfo(image["archive"]).file_size == image["archive_bytes"], "artifact_tar_size_changed")
                while chunk := stream.read(1024 * 1024):
                    checksum.update(chunk)
                    out.write(chunk)
            require(checksum.hexdigest() == image["archive_sha256"], "artifact_tar_digest_changed")
            decompress_archive(compressed, target, image["archive_uncompressed_bytes"])
            compressed.unlink()
    else:
        with timing.measure("image-save", item["role"]):
            guard()
            host.run(["/usr/bin/docker", "image", "save", "-o", str(target), item["identity"]], timeout=300)
    return target


@contextlib.contextmanager
def prepared_image_evidence(plan, assets, guard):
    """Validate prepared reports while holding the scanner lock across the caller's boundary."""
    policy = host.config(plan)["admin_gate"]
    cache = Path(policy["scanner_cache"])
    folder = simple.SESSIONS / plan["session"]
    roles = {simple.asset_role(target) for target in plan["targets"]}
    with simple.runtime_lock(cache, session_directory=True) as locked:
        generation = database(cache)
        require(generation is not None, "restage_database_update_required")
        for role in ("api", "admin"):
            if role in roles:
                decision = json.loads(host.checked_file(folder / (role + "-scan-decision.json"), True))
                require(decision["result"] == "PASS" and decision["selection"]["database"] == generation,
                        "restage_scan_required")
                scan, _ = reports(plan, assets[role], policy, guard, cache_check=locked)
                require(scan == decision["scan"], "staged_scan_binding_changed")

        def check():
            guard()
            locked()
            require(database(cache) == generation, "restage_scan_required")

        yield check


def reports(plan, item, policy, guard, *, legacy_sbom=None, cache_check=None):
    root = simple.SESSIONS / "security"
    folder = simple.SESSIONS / plan["session"]
    cache = Path(policy["scanner_cache"])
    simple.trusted(root, private=True, directory=True)
    scanner = policy["scanner"]
    require(re.fullmatch(r"aquasec/trivy:[\w.-]+@sha256:[a-f0-9]{64}", scanner), "unregistered_admin_scanner")
    common = dict(image=item["identity"], source=item["source"], recipe=item["recipe"], scanner=scanner)
    allow_work = cache_check is None and not timing.cached_only.get()
    docker = ["/usr/bin/docker", "run", "--rm", "--pull=never", "--cap-drop=ALL",
              "--security-opt=no-new-privileges", "--cpus=1", "--memory=1g"]
    def failure(reason, db=None, *, status=None, output=None, kind="scan"):
        output_hash = None
        if output and output.is_file() and not output.is_symlink():
            output_hash = hashlib.sha256(host.checked_file(output)).hexdigest()
        evidence = dict(**common, database=db, conditions=list(SCAN if kind == "scan" else SBOM),
                        reason=reason, exit_status=status, output_sha256=output_hash)
        simple.persist(folder / (item["role"] + "-" + simple.digest(evidence)[7:] + "-failure.json"), evidence)
        simple.persist(folder / (item["role"] + "-scan-error.json"),
                       evidence)
        raise simple.Hold(reason)

    lock = (simple.runtime_lock(cache, session_directory=True) if cache_check is None
            else contextlib.nullcontext(cache_check))
    with lock as check, tempfile.TemporaryDirectory(dir=root) as temp:
        work = Path(temp)
        def checked():
            guard()
            check()
        def generation():
            try:
                return database(cache)
            except (KeyError, ValueError, TypeError, OSError):
                failure("scanner_database_invalid")
        db = generation()
        with timing.measure("cache-check", "trivy-db") as trace:
            trace["result"] = "usable" if db else "update-required"
        if db is None:
            require(allow_work, "restage_database_update_required")
            with timing.measure("trivy-db-update", item["role"]):
                checked()
                try:
                    host.run(docker + ["-v", str(cache)+":/root/.cache", scanner, "image", "--skip-version-check",
                                       "--download-db-only"], timeout=600)
                except (subprocess.SubprocessError, OSError):
                    failure("scanner_database_update_failed")
                db = generation()
                if db is None:
                    failure("scanner_database_update_invalid")
        tar = None
        refs = []
        findings = []
        for kind, inputs in (("scan", dict(**common, database=db, arguments=list(SCAN))),
                             ("sbom", dict(**common, arguments=list(SBOM)))):
            label = item["role"] + "-" + kind + "-" + simple.digest(inputs)[7:]
            saved = root / label
            previous_inputs = root / (item["role"] + "-" + kind + "-" + simple.digest(item["identity"])[7:] + "-inputs.json")
            with timing.measure("cache-check", kind) as observation:
                hit = saved.exists()
                observation["result"] = "hit" if hit else "miss"
                observation["key"] = label
                observation["reason"] = "identical-inputs" if hit else "no-record-for-inputs"
                observation["inputs"] = inputs
                if not hit and previous_inputs.exists():
                    previous = json.loads(host.checked_file(previous_inputs, True))
                    observation["changed"] = sorted(key for key in inputs if inputs[key] != previous.get(key))
                if hit:
                    try:
                        record = json.loads(host.checked_file(saved / "record.json", True))
                        require(record["inputs"] == inputs and record["ref"]["path"] == str(saved / "report.json"),
                                "cached_report_binding_changed")
                        report = read_report(record["ref"])
                    except (KeyError, TypeError, ValueError, OSError) as exc:
                        reason = str(exc) if isinstance(exc, simple.Hold) else "cached_report_invalid"
                        failure(reason, db, kind=kind)
            if not hit:
                require(allow_work, "restage_" + kind + "_required")
                output = work / kind
                output.mkdir(mode=0o700)
                file = output / "report.json"
                legacy_key = simple.digest([item["identity"], item["recipe"], scanner, policy.get("node"),
                                            policy.get("next")])[7:]
                legacy_path = root / (item["role"] + "-" + legacy_key) / "sbom.json"
                if kind == "sbom" and legacy_sbom is None:
                    legacy_sbom = policy.get("retained", {}).get(item["identity"], {}).get("sbom")
                if kind == "sbom" and legacy_sbom and legacy_sbom["path"] == str(legacy_path):
                    valid_sbom(read_report(legacy_sbom), item)
                    shutil.copyfile(legacy_path, file)
                    require(hashlib.sha256(file.read_bytes()).hexdigest() == legacy_sbom["sha256"],
                            "legacy_sbom_changed")
                    status = 0
                else:
                    require(shutil.disk_usage(root).free > 4 * 1024**3, "admin_scan_needs_4gib_space")
                    if tar is None:
                        tar = archive(folder, item, work, checked)
                    args = docker + ["--network=none", "-v", str(tar)+":/image.tar:ro", "-v", str(output)+":/reports",
                                     "-v", str(cache)+":/root/.cache", scanner, "image", "--skip-version-check",
                                     "--skip-db-update", "--input", "/image.tar", "--output", "/reports/report.json"]
                    flags = [*SCAN, "--exit-code", "42", "--format", "json"] if kind == "scan" else list(SBOM)
                    with timing.measure(kind, item["role"]):
                        checked()
                        try:
                            status = subprocess.run(args + flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                                    timeout=600 if kind == "scan" else 300).returncode
                        except (subprocess.SubprocessError, OSError):
                            failure("scanner_execution_failed", db)
                    if status not in ((0, 42) if kind == "scan" else (0,)):
                        failure("scanner_execution_failed", db, status=status, output=file, kind=kind)
                if not file.is_file() or file.is_symlink():
                    failure("scan_report_missing", db, status=status, kind=kind)
                os.chmod(file, 0o600)
                try:
                    raw = host.checked_file(file, True)
                    report = json.loads(raw)
                    if kind == "scan":
                        findings = valid_scan(report, item)
                        require(bool(findings) == (status == 42), "scan_exit_report_mismatch")
                    else:
                        valid_sbom(report, item)
                except (KeyError, ValueError, TypeError, simple.Hold):
                    failure("scan_report_invalid", db, status=status, output=file, kind=kind)
                require(generation() == db, "scanner_database_changed")
                ref = dict(path=str(saved / "report.json"), sha256=hashlib.sha256(raw).hexdigest())
                record = dict(inputs=inputs, ref=ref, exit_status=status)
                simple.persist(output / "record.json", record)
                checked()
                os.rename(output, saved)
            if not hit or not previous_inputs.exists():
                simple.persist(previous_inputs, inputs)
            if kind == "scan":
                findings = valid_scan(report, item)
                require(record["exit_status"] == (42 if findings else 0), "scan_exit_report_mismatch")
                require(BLOCK <= COLLECTED, "scan_coverage_insufficient")
                blocked = bool(BLOCK.intersection(findings))
                verdict = "FAIL" if blocked else "PASS"
                decision = dict(scan=record["ref"], selection=inputs, policy=sorted(BLOCK),
                                result=verdict, exit_status=record["exit_status"])
                simple.persist(folder / (item["role"] + "-scan-decision.json"), decision)
                require(not blocked, "fixable_high_critical_findings")
            else:
                valid_sbom(report, item)
            refs.append(record["ref"])
        require(generation() == db, "scanner_database_changed")
        return refs
