"""OLD Platform step 3. A dependency disposition only, never promotion or GO."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

CONTROL = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CONTROL))
from scripts.ci.security_gate import SecurityFailure, validate_dependency_audits
from scripts.release.readiness.change import classify, git, security_posture, validate_authority
from scripts.release.readiness.records import (
    DIGEST, SHA, RecordError, digest, fields, load, matches, require, seal, text, timestamp,
)

# Protected OLD handoff. No environment, repository or CLI selection of publishers.
EVIDENCE = Path("/var/lib/oripa-v2-evidence/platform-security")
BASELINE = ".ci/baselines/dependency-advisories.json"
AUTHORITY = "manifests/platform-production-approved-source.json"
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}")
IMPACTS = {"auth", "secrets", "personal_data", "payment", "points", "draw"}
ELIGIBLE = {"medium", "moderate", "low"}


def protected(path):
    for parent in path.parents:
        info = parent.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0
                and not info.st_mode & 0o022, "UNTRUSTED_DIRECTORY")
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == 0
            and not info.st_mode & 0o077, "UNTRUSTED_RECEIPT")
    return load(path)


def independent(path):
    """The evaluator must not be able to author or replace approval evidence."""
    require(EVIDENCE in path.parents, "UNTRUSTED_DIRECTORY")
    current = path
    while current != EVIDENCE:
        require(not os.access(current, os.W_OK, effective_ids=True), "WRITABLE_APPROVAL_SOURCE")
        current = current.parent
    return protected(path)


def file_digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(part)
    return "sha256:" + result.hexdigest()


def replay(source, archive, release, observation):
    """Recompute the original development and posture record from protected fresh audits."""
    fields(observation, "issuer observed_at control_sha target dependency_fingerprint audits statuses reviews")
    target = observation["target"]
    fields(target, "repository site release use_scope source_sha tree_sha workflow_sha run_id attempt "
                   "artifact_id artifact_digest")
    require(observation["issuer"] == "old-platform-step3" and target["repository"] == "ideal-sol/oripa"
            and release == target["release"] and matches(IDENTIFIER, target["site"])
            and text(target["use_scope"]) and matches(SHA, target["source_sha"])
            and matches(SHA, target["workflow_sha"])
            and all(type(target[k]) is int and target[k] > 0 for k in ("run_id", "attempt", "artifact_id"))
            and matches(DIGEST, target["artifact_digest"])
            and file_digest(archive) == target["artifact_digest"], "CANDIDATE_MISMATCH")
    control = observation["control_sha"]
    head = target["source_sha"]
    require(matches(SHA, control) and git(CONTROL, "rev-parse", "HEAD").decode().strip() == control
            and not git(CONTROL, "status", "--porcelain")
            and git(source, "rev-parse", "HEAD").decode().strip() == head, "CHECKOUT_MISMATCH")
    git(CONTROL, "merge-base", "--is-ancestor", target["workflow_sha"], control)
    for revision in (target["workflow_sha"], control):
        authority = validate_authority(CONTROL, revision, AUTHORITY, revision)
        require(authority["provenance"] == "PROTECTED_BASE_ANCESTOR"
                and authority["source_sha"] == head and authority["source_tree"] == target["tree_sha"],
                "SOURCE_AUTHORITY_MISMATCH")

    base = git(source, "rev-parse", head + "^").decode().strip()
    change = classify(source, base, head)
    require(change["tree_sha"] == target["tree_sha"]
            and change["head_components"]["dependency"] == observation["dependency_fingerprint"],
            "DEPENDENCY_IDENTITY_MISMATCH")
    for path in change["dependency_inputs"]["head"]:
        require((source / path).read_bytes() == git(source, "show", head + ":" + path),
                "AUDIT_INPUT_CHANGED")
    require(git(source, "show", base + ":" + BASELINE) == git(source, "show", head + ":" + BASELINE)
            == git(CONTROL, "show", control + ":" + BASELINE) == (CONTROL / BASELINE).read_bytes(),
            "BASELINE_REVIEW_REQUIRED")
    require(isinstance(observation["audits"], dict), "INCOMPLETE_AUDIT")
    for audit in observation["audits"].values():
        require(isinstance(audit, dict) and not any(audit.get(field) for field in
                ("errors", "ignored-advisories", "muted", "abandoned")), "INCOMPLETE_AUDIT")
    record = validate_dependency_audits(source, observation["audits"], observation["statuses"],
                                        load(CONTROL / BASELINE), change)
    security_posture(record, {key: change[key] for key in ("repository", "base_sha", "head_sha", "tree_sha")})
    return record


def advisory_digest(finding, audits):
    # Preserve changes to affected/fixed ranges, exploit data and other advisory facts.
    # Different dependency paths are already individual findings.
    if finding["source"] == "composer":
        entries = audits["composer"]["advisories"][finding["package"]]
        selected = [row for row in entries
                    if (row.get("advisoryId") or row.get("cve")) == finding["advisory_id"]]
        require(len(selected) == 1 and selected[0].get("packageName", finding["package"]) == finding["package"],
                "AMBIGUOUS_ADVISORY")
        data = selected[0]
    else:
        def metadata(suffix):
            entry = audits[finding["scope"] + suffix]["advisories"][finding["audit_id"]]
            return {k: v for k, v in entry.items() if k != "findings"}

        data = metadata("-pnpm")
        if finding["runtime_scope"] == "RUNTIME":
            require(data == metadata("-prod"), "PROD_ADVISORY_MISMATCH")
    return digest({k: v for k, v in data.items() if k not in {
        "reportedAt", "updated", "created", "updated_at", "published_at",
    }}, None)


def bounded(review):
    try:
        fields(review, "execution_path reachability external_input exploitation impacts defect "
                       "evidence rationale mitigation owner tracking")
    except RecordError:
        return False
    return (all(text(review[k]) and review[k].strip().upper() not in {"UNKNOWN", "TBD", "N/A"}
                for k in ("execution_path", "evidence", "rationale", "mitigation", "owner", "tracking"))
            and review["reachability"] in ("UNREACHABLE", "BOUNDED")
            and review["external_input"] in ("NONE", "CONSTRAINED")
            and review["exploitation"] == "NO_KNOWN_EXPLOITATION"
            and review["defect"] in ("SEV-2", "SEV-3")
            and isinstance(review["impacts"], dict) and set(review["impacts"]) == IMPACTS
            and all(value in ("NONE", "BOUNDED") for value in review["impacts"].values()))


def active_decisions(release, observation, now):
    """Management independently checks the live disposition and original Human message."""
    folder = EVIDENCE / "management" / release
    register = independent(folder / "current.json")
    fields(register, "issuer observation_digest checked_at decisions")
    require(register["issuer"] == "release-management" and isinstance(register["decisions"], list)
            and register["observation_digest"] == digest(observation, None)
            and timestamp(observation["observed_at"]) <= timestamp(register["checked_at"]) <= now,
            "DECISION_INVENTORY_STALE")
    active = {}
    revoked = set()
    events = set()
    for item in register["decisions"]:
        fields(item, "subject event_id actor decided_at expires_at state")
        subject, event_id = item["subject"], item["event_id"]
        require(matches(DIGEST, subject) and matches(IDENTIFIER, event_id) and event_id not in events
                and item["state"] in ("ACTIVE", "REVOKED") and text(item["actor"]),
                "DECISION_INVALID")
        events.add(event_id)
        if item["state"] == "REVOKED":
            revoked.add(subject)
            continue
        require(subject not in active, "DECISION_AMBIGUOUS")
        # Cross-check against the independently retained original event. The
        # inventory, assessment and candidate cannot supply the message text.
        event = independent(EVIDENCE / "human-events" / (event_id + ".json"))
        fields(event, "type event_id actor timestamp reference message")
        statement = f"ACCEPT PLATFORM DEPENDENCY {release} {subject} UNTIL {item['expires_at']}"
        require(event["type"] == "user_message" and event["event_id"] == event_id
                and event["actor"] == item["actor"] and event["timestamp"] == item["decided_at"]
                and text(event["reference"]) and event["message"] == statement
                and timestamp(item["decided_at"]) <= timestamp(register["checked_at"])
                and timestamp(item["decided_at"]) < timestamp(item["expires_at"]),
                "HUMAN_EVENT_MISMATCH")
        active[subject] = {**item, "reference": event["reference"]}
    # This is a current inventory. Neither ordering nor decided_at resolves a conflict.
    conflicts = revoked.intersection(active)
    for subject in conflicts:
        del active[subject]
    return active, conflicts, digest(register, None)


def evaluate(release, source, archive):
    require(matches(IDENTIFIER, release), "INVALID_RELEASE")
    path = EVIDENCE / "observations" / release / "current.json"
    observation = protected(path)
    record = replay(source, archive, release, observation)
    now = datetime.now(timezone.utc)
    require(timestamp(observation["observed_at"]) <= now, "AUDIT_FROM_FUTURE")
    reviews = observation["reviews"]
    require(isinstance(reviews, dict), "REVIEW_INVENTORY_INVALID")
    decisions, conflicts, register_digest = {}, set(), None
    authority = "NOT_REQUIRED"
    rows = []
    if record["unapproved_findings"]:
        try:
            decisions, conflicts, register_digest = active_decisions(release, observation, now)
            authority = "VERIFIED_INVENTORY"
        except (OSError, ValueError, TypeError, KeyError) as error:
            # Invalid authority never erases the raw report or authorizes a finding.
            decisions = {}
            authority = str(error) if isinstance(error, RecordError) else "UNVERIFIED_INVENTORY"
    seen = set()
    for finding in record["current_security_findings"]:
        key = digest(finding, None)
        require(key not in seen, "DUPLICATE_FINDING")
        seen.add(key)
        row = {"finding": finding, "finding_key": key, "state": "HOLD"}
        rows.append(row)
        if finding["severity"] not in ELIGIBLE | {"high", "critical"}:
            row["reason"] = "UNCLASSIFIED"
        elif finding["approved"]:
            row["state"] = "EXISTING_POLICY"
        elif finding["severity"] not in ELIGIBLE:
            row["reason"] = "OUTSIDE_LIMITED_POLICY"
        elif key not in reviews or not bounded(reviews[key]):
            row["reason"] = "REVIEW_REQUIRED"
        else:
            terms = {"policy": "platform-dependency/v1", "target": observation["target"],
                     "dependency_fingerprint": record["dependency_fingerprint"], "finding": finding,
                     "advisory": advisory_digest(finding, observation["audits"]), "review": reviews[key]}
            subject = digest(terms, None)
            row.update(subject=subject, terms=terms)
            decision = decisions.get(subject)
            if subject in conflicts:
                row["reason"] = "DECISION_STATE_CONFLICT"
            elif not decision:
                row["reason"] = "NO_CURRENT_HUMAN_DECISION"
            elif timestamp(decision["expires_at"]) <= now:
                row["reason"] = "EXPIRED"
            else:
                row.update(state="ACCEPTED_UNFIXED_TRACKED", decision=decision)

    require(protected(path) == observation, "OBSERVATION_MOVED")
    now = datetime.now(timezone.utc)
    if register_digest:
        require(active_decisions(release, observation, now) == (decisions, conflicts, register_digest),
                "DECISIONS_MOVED")
        for row in rows:
            if "decision" in row and timestamp(row["decision"]["expires_at"]) <= now:
                row.update(state="HOLD", reason="EXPIRED")
    accepted = sum(row["state"] == "ACCEPTED_UNFIXED_TRACKED" for row in rows)
    holds = sum(row["state"] == "HOLD" for row in rows)
    unmatched = sorted(set(decisions) - {row.get("subject") for row in rows})
    return seal({
        "producer": "scripts.ci.production_security/v1", "control_sha": observation["control_sha"],
        "evaluated_at": now.isoformat(), "observed_at": observation["observed_at"],
        "target": observation["target"], "observation_digest": digest(observation, None),
        "register_digest": register_digest, "decision_evidence": authority,
        "original": record, "dispositions": rows,
        "accepted_unfixed": accepted, "remaining_holds": holds, "unmatched_subjects": unmatched,
        "production_dependency_result": "HOLD" if holds else "PASS_WITH_TRACKING" if accepted else "PASS",
        "production_go": False, "activation_authorized": False,
    }, "record_digest")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release")
    parser.add_argument("source", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    try:
        result = evaluate(args.release, args.source, args.archive)
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError, SecurityFailure) as error:
        reason = str(error) if isinstance(error, RecordError) else "INVALID_OR_MISSING_EVIDENCE"
        result = {"production_dependency_result": "HOLD", "reason": reason, "production_go": False}
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return int(result["production_dependency_result"] == "HOLD")


if __name__ == "__main__":
    raise SystemExit(main())
