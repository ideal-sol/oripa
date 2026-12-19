#!/usr/bin/env python3
"""Guarded V2-only PostgreSQL and Redis lifecycle for development and CI."""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import tempfile
import time
from typing import Any, Iterable


MIGRATION_PATH = "apps/api/database/migrations-v2"
CONTAINER_MIGRATION_PATH = "database/migrations-v2"
V1_MIGRATION_PATH = "apps/api/database/migrations"
V1_PROJECT = "oripa"
V1_VOLUMES = {"oripa_postgres_data", "oripa_redis_data"}
ALLOWED_ENVIRONMENTS = {"local", "testing"}
REQUIRED_ENV_KEYS = {
    "COMPOSE_PROJECT_NAME",
    "V2_APP_ENV",
    "V2_APP_KEY",
    "V2_AUDIT_HMAC_KEY",
    "V2_PII_CORRELATION_KEY",
    "V2_DB_HOST",
    "V2_DB_PORT",
    "V2_DB_DATABASE",
    "V2_DB_USERNAME",
    "V2_DB_PASSWORD",
    "V2_REDIS_HOST",
    "V2_REDIS_PORT",
    "V2_REDIS_PASSWORD",
}
EXPECTED_V2_SCHEMA_INVENTORY = [
    "public.account_closure_codes",
    "public.account_closure_late_payments",
    "public.account_closure_phone_bans",
    "public.account_closures",
    "public.admin_authentication_policy",
    "public.admin_invitations",
    "public.admin_recovery_codes",
    "public.admin_sessions",
    "public.admin_totp_methods",
    "public.admin_webauthn_credentials",
    "public.admins",
    "public.agencies",
    "public.agency_advertising_codes",
    "public.agency_sessions",
    "public.audit_daily_digests",
    "public.audit_logs",
    "public.catalog_categories",
    "public.catalog_gacha_publish_schedules",
    "public.catalog_gacha_rank_video_items",
    "public.catalog_gacha_rank_video_revisions",
    "public.catalog_gacha_ranks",
    "public.catalog_gacha_tags",
    "public.catalog_gacha_version_prize_display",
    "public.catalog_gacha_version_prizes",
    "public.catalog_gacha_version_ranks",
    "public.catalog_gacha_version_tags",
    "public.catalog_gacha_versions",
    "public.catalog_gachas",
    "public.catalog_import_runs",
    "public.catalog_minimum_guarantees",
    "public.catalog_presentation_assets",
    "public.catalog_prize_display_history",
    "public.catalog_prizes",
    "public.catalog_probability_entries",
    "public.catalog_probability_stages",
    "public.catalog_probability_versions",
    "public.catalog_rank_assets",
    "public.catalog_rank_effect_materials",
    "public.catalog_rank_master_revisions",
    "public.catalog_rank_masters",
    "public.catalog_ranks",
    "public.catalog_tags",
    "public.contact_inquiries",
    "public.contact_internal_notes",
    "public.contact_reply_requests",
    "public.contact_status_histories",
    "public.contact_user_messages",
    "public.content_banner_asset_operations",
    "public.content_banner_categories",
    "public.content_banner_import_jobs",
    "public.content_banner_import_rows",
    "public.content_banners",
    "public.content_notices",
    "public.content_page_categories",
    "public.content_static_pages",
    "public.content_version_assets",
    "public.content_versions",
    "public.draw_requests",
    "public.draw_results",
    "public.export_jobs",
    "public.external_identity_account_histories",
    "public.external_identity_accounts",
    "public.external_identity_transactions",
    "public.financial_admission_generations",
    "public.fincode_card_registration_intents",
    "public.fincode_cards",
    "public.fincode_customers",
    "public.fincode_payment_attempts",
    "public.gacha_draw_states",
    "public.gacha_notice_defaults",
    "public.game_actions",
    "public.game_balances",
    "public.game_builds",
    "public.game_candidates",
    "public.game_confirmations",
    "public.game_daily_returns",
    "public.game_details",
    "public.game_events",
    "public.game_exposures",
    "public.game_fixed_wins",
    "public.game_mismatches",
    "public.game_parents",
    "public.game_probes",
    "public.game_products",
    "public.game_recovery",
    "public.game_reference_applications",
    "public.game_references",
    "public.game_releases",
    "public.game_rounds",
    "public.game_schedules",
    "public.game_sets",
    "public.game_spin_keys",
    "public.game_tags",
    "public.idempotency_records",
    "public.line_automated_outcomes",
    "public.line_automated_template_versions",
    "public.line_automated_templates",
    "public.line_bots",
    "public.line_chat_events",
    "public.line_chat_messages",
    "public.line_conversations",
    "public.line_deliveries",
    "public.line_delivery_batches",
    "public.line_delivery_recipients",
    "public.line_delivery_settings",
    "public.line_friend_id_runs",
    "public.line_friend_id_staging",
    "public.line_friend_observations",
    "public.line_friendships",
    "public.line_login_settings",
    "public.line_media_assets",
    "public.line_media_intents",
    "public.line_message_templates",
    "public.line_messaging_settings",
    "public.line_pending_follows",
    "public.line_quota_accounts",
    "public.line_quota_charges",
    "public.line_quota_periods",
    "public.line_recovered_friends",
    "public.line_template_categories",
    "public.line_webhook_events",
    "public.mail_deliveries",
    "public.mail_templates",
    "public.member_rank_achievements",
    "public.member_rank_bonus_recoveries",
    "public.member_rank_changes",
    "public.member_rank_compensation_entries",
    "public.member_rank_cumulative_events",
    "public.member_rank_entitlements",
    "public.member_rank_manual_changes",
    "public.member_rank_month_totals",
    "public.member_rank_monthly_jobs",
    "public.member_rank_payment_adjustments",
    "public.member_rank_point_entries",
    "public.member_rank_prelaunch_authorizations",
    "public.member_rank_prelaunch_excluded_origins",
    "public.member_rank_prelaunch_runs",
    "public.member_rank_promotion_jobs",
    "public.member_rank_purchase_bonuses",
    "public.member_rank_setting_values",
    "public.member_rank_setting_versions",
    "public.member_rank_settings",
    "public.member_rank_states",
    "public.member_rank_transfer_allowances",
    "public.member_rank_transfer_histories",
    "public.migrations",
    "public.notion_inventory_cache",
    "public.notion_sync_pages",
    "public.notion_sync_runs",
    "public.notion_sync_snapshot",
    "public.notion_sync_state",
    "public.outbox_messages",
    "public.password_reset_tokens",
    "public.payment_adjustment_point_impacts",
    "public.payment_adjustment_point_operations",
    "public.payment_adjustment_prize_actions",
    "public.payment_adjustment_status_histories",
    "public.payment_adjustments",
    "public.payment_commercial_classifications",
    "public.payment_limited_bonus_snapshots",
    "public.payment_point_grants",
    "public.payment_progress_events",
    "public.payment_provider_event_attempts",
    "public.payment_provider_events",
    "public.payment_provider_operations",
    "public.payment_receipt_snapshots",
    "public.payment_status_histories",
    "public.payments",
    "public.point_adjustments",
    "public.point_balance_snapshots",
    "public.point_ledger_entries",
    "public.point_lot_reservations",
    "public.point_lots",
    "public.point_operations",
    "public.point_purchase_plan_limited_bonus_campaigns",
    "public.point_purchase_plans",
    "public.point_reconciliation_discrepancies",
    "public.point_reconciliation_runs",
    "public.pre_registration_batches",
    "public.pre_registration_grants",
    "public.pre_registration_settings",
    "public.pre_registration_targets",
    "public.prize_exchange_request_items",
    "public.prize_exchange_requests",
    "public.prize_inventories",
    "public.prize_inventory_adjustments",
    "public.qa_draw_executions",
    "public.qa_draw_plan_assignments",
    "public.qa_draw_plan_items",
    "public.qa_draw_plans",
    "public.qa_gacha_guarantee_assignments",
    "public.qa_test_user_modes",
    "public.referral_point_settings",
    "public.shipping_addresses",
    "public.shipping_minimum_point_settings",
    "public.shipping_request_items",
    "public.shipping_request_status_histories",
    "public.shipping_requests",
    "public.sms_verification_challenges",
    "public.stripe_checkout_attempts",
    "public.stripe_checkout_sessions",
    "public.user_advertising_attributions",
    "public.user_conversion_events",
    "public.user_email_change_requests",
    "public.user_email_verifications",
    "public.user_phone_numbers",
    "public.user_prize_status_histories",
    "public.user_prizes",
    "public.user_referrals",
    "public.user_remember_devices",
    "public.user_sessions",
    "public.user_tag_assignments",
    "public.user_tags",
    "public.users",
    "public.wallets",
]


class GuardFailure(RuntimeError):
    """A redacted validation or lifecycle failure."""


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00", "Z"
    )


def run(
    command: list[str],
    *,
    cwd: Path,
    input_bytes: bytes | None = None,
    capture: bool = True,
) -> bytes:
    environment = os.environ.copy()
    environment["COMPOSE_BAKE"] = "false"
    try:
        completed = subprocess.run(
            command,
            cwd=cwd,
            env=environment,
            input=input_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )
    except subprocess.CalledProcessError as error:
        executable = Path(command[0]).name
        safe_operations = {
            "build",
            "config",
            "exec",
            "network",
            "ps",
            "run",
            "up",
            "volume",
        }
        operation = next((item for item in command[1:] if item in safe_operations), None)
        suffix = f" during {operation}" if operation is not None else ""
        detail = ""
        if operation in {"exec", "run", "up"}:
            lines = (
                error.stdout.decode("utf-8", errors="replace").splitlines()
                + error.stderr.decode("utf-8", errors="replace").splitlines()
            )
            selected_indexes = set()
            priority_indexes = set()
            for index, line in enumerate(lines):
                if re.search(
                    r"(?i)^\s*(?:\d+\)\s+[\w\\]+::|failed asserting\b|"
                    r"there (?:was|were) \d+ (?:errors?|failures?)\b|"
                    r"(?:PHP )?(?:fatal error|parse error)\b|error:|"
                    r"[\w\\]*(?:Exception|Error):|SQLSTATE\[|"
                    r"Tests:.*(?:Errors|Failures):|(?:FAILURES|ERRORS)!)",
                    line,
                ):
                    priority_indexes.add(index)
                if re.search(
                    r"(?i)error|exception|sqlstate|failed|failure|migration|"
                    r"syntax|undefined|constraint|asserting",
                    line,
                ):
                    selected_indexes.update(
                        range(max(0, index - 3), min(len(lines), index + 6))
                    )
            candidates = [
                lines[index].strip()[:400]
                for index in sorted(priority_indexes) + sorted(selected_indexes - priority_indexes)
                if lines[index].strip()
                and not re.search(
                    r"(?i)password|secret|token|authorization|cookie|private.?key|email|"
                    r"[\w.+-]+@[\w.-]+\.[a-z]{2,}|(?:\d{1,3}\.){3}\d{1,3}|"
                    r"\+\d[\d ()-]{8,}\d",
                    lines[index],
                )
            ]
            if candidates:
                detail = ": "+" | ".join(candidates[:20] + candidates[-4:])[:2400]
        raise GuardFailure(f"{executable} operation failed{suffix}{detail}") from error
    return completed.stdout if capture else b""


def parse_env_file(path: Path) -> dict[str, str]:
    if path.is_symlink():
        raise GuardFailure("Env File must not be a symlink")
    if not path.is_file():
        raise GuardFailure("Env File is missing")
    if any(part.lower() in {"prod", "production"} for part in path.parts):
        raise GuardFailure("Production Credential path is prohibited")
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        raise GuardFailure("Env File must not be readable by group or other")
    if path.is_relative_to(Path("/etc")) and path.stat().st_uid != 0:
        raise GuardFailure("Env File under /etc must be owned by root")

    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise GuardFailure("Env File contains an invalid entry")
        key, value = line.split("=", 1)
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", key):
            raise GuardFailure("Env File contains an invalid key")
        if key in values or not value or "\x00" in value:
            raise GuardFailure("Env File contains an invalid value")
        values[key] = value
    missing = sorted(REQUIRED_ENV_KEYS - values.keys())
    if missing:
        raise GuardFailure("Env File is missing required V2 values")
    if values.keys() != REQUIRED_ENV_KEYS:
        raise GuardFailure("Env File contains an unexpected credential field")
    return values


def validate_project(project: str) -> None:
    if project == V1_PROJECT or project.startswith("oripa_"):
        raise GuardFailure("V1 Compose Project is prohibited")
    if project != "oripa-v2-dev" and not re.fullmatch(
        r"mig[0-9]{3}[a-z]?-v2-[a-z0-9][a-z0-9-]{5,48}", project
    ):
        raise GuardFailure("Compose Project is outside the V2 allowlist")


def validate_migration_path(repository: Path, migration_path: str | None) -> Path:
    if not migration_path:
        raise GuardFailure("V2 Migration Path is required")
    if migration_path == V1_MIGRATION_PATH or migration_path.endswith(
        "/database/migrations"
    ):
        raise GuardFailure("V1 Migration Path is prohibited")
    if migration_path != MIGRATION_PATH:
        raise GuardFailure("Unexpected Migration Path")
    resolved = (repository / migration_path).resolve()
    if not resolved.is_relative_to(repository.resolve()) or not resolved.is_dir():
        raise GuardFailure("V2 Migration Path is unavailable")
    return resolved


def validate_values(values: dict[str, str], project: str) -> None:
    validate_project(project)
    if values["COMPOSE_PROJECT_NAME"] != project:
        raise GuardFailure("Compose Project does not match Env File")
    if values["V2_APP_ENV"].lower() not in ALLOWED_ENVIRONMENTS:
        raise GuardFailure("Production or unexpected environment is prohibited")
    if values["V2_DB_HOST"] != "postgres" or values["V2_REDIS_HOST"] != "redis":
        raise GuardFailure("Unexpected Database or Redis Host")
    if values["V2_DB_PORT"] != "5432" or values["V2_REDIS_PORT"] != "6379":
        raise GuardFailure("Unexpected Database or Redis Port")
    if not re.fullmatch(r"oripa_v2_[a-z0-9_]{3,48}", values["V2_DB_DATABASE"]):
        raise GuardFailure("Database name is outside the V2 namespace")
    if not re.fullmatch(r"oripa_v2_[a-z0-9_]{3,48}", values["V2_DB_USERNAME"]):
        raise GuardFailure("Database user is outside the V2 namespace")
    if len(values["V2_DB_PASSWORD"]) < 24 or len(values["V2_REDIS_PASSWORD"]) < 24:
        raise GuardFailure("Generated credentials do not meet minimum length")
    if not values["V2_APP_KEY"].startswith("base64:"):
        raise GuardFailure("V2 Application key format is invalid")
    try:
        decoded = base64.b64decode(values["V2_APP_KEY"][7:], validate=True)
    except ValueError as error:
        raise GuardFailure("V2 Application key format is invalid") from error
    if len(decoded) != 32:
        raise GuardFailure("V2 Application key length is invalid")
    if not values["V2_AUDIT_HMAC_KEY"].startswith("base64:"):
        raise GuardFailure("V2 Audit HMAC key format is invalid")
    try:
        audit_key = base64.b64decode(
            values["V2_AUDIT_HMAC_KEY"][7:], validate=True
        )
    except ValueError as error:
        raise GuardFailure("V2 Audit HMAC key format is invalid") from error
    if len(audit_key) < 32:
        raise GuardFailure("V2 Audit HMAC key length is invalid")
    if not values["V2_PII_CORRELATION_KEY"].startswith("base64:"):
        raise GuardFailure("V2 PII correlation key format is invalid")
    try:
        pii_key = base64.b64decode(
            values["V2_PII_CORRELATION_KEY"][7:], validate=True
        )
    except ValueError as error:
        raise GuardFailure("V2 PII correlation key format is invalid") from error
    if len(pii_key) < 32:
        raise GuardFailure("V2 PII correlation key length is invalid")


def compose_command(
    repository: Path, compose_file: Path, env_file: Path, project: str
) -> list[str]:
    return [
        "docker",
        "compose",
        "--project-name",
        project,
        "--env-file",
        str(env_file),
        "--file",
        str(compose_file),
    ]


def validate_compose(
    repository: Path,
    compose_file: Path,
    env_file: Path,
    project: str,
    values: dict[str, str],
) -> dict[str, Any]:
    if compose_file.resolve() != (repository / "docker-compose.v2.yml").resolve():
        raise GuardFailure("Unexpected Compose File")
    config_bytes = run(
        compose_command(repository, compose_file, env_file, project)
        + ["--profile", "identity-mail", "config", "--format", "json"],
        cwd=repository,
    )
    try:
        config = json.loads(config_bytes)
    except json.JSONDecodeError as error:
        raise GuardFailure("Compose Config is invalid") from error
    services = config.get("services", {})
    if set(services) != {
        "api",
        "identity-mail-worker",
        "admin",
        "postgres",
        "redis",
    }:
        raise GuardFailure("Unexpected V2 Compose services")
    if not str(services["postgres"].get("image", "")).startswith("postgres:17"):
        raise GuardFailure("PostgreSQL major version is invalid")
    if not str(services["redis"].get("image", "")).startswith("redis:7"):
        raise GuardFailure("Redis major version is invalid")
    if services["identity-mail-worker"].get("profiles") != ["identity-mail"]:
        raise GuardFailure("V2 identity mail worker profile is invalid")
    for service_name in ("postgres", "redis"):
        if services[service_name].get("ports"):
            raise GuardFailure("Database and Redis Host Ports are prohibited")
        if services[service_name].get("container_name"):
            raise GuardFailure("Fixed Container names are prohibited")
    for service in services.values():
        if service.get("container_name"):
            raise GuardFailure("Fixed Container names are prohibited")
    volumes = config.get("volumes", {})
    expected_volume_names = {
        f"{project}_v2_api_assets",
        f"{project}_v2_postgres",
        f"{project}_v2_redis",
    }
    actual_volume_names = {
        str(value.get("name")) for value in volumes.values() if isinstance(value, dict)
    }
    if set(volumes) != {"v2_api_assets", "v2_postgres", "v2_redis"}:
        raise GuardFailure("V2 Volume isolation is invalid")
    if actual_volume_names != expected_volume_names or actual_volume_names & V1_VOLUMES:
        raise GuardFailure("V2 Volume isolation is invalid")
    networks = config.get("networks", {})
    if set(networks) != {"v2_private", "v2_api_egress"}:
        raise GuardFailure("V2 Network isolation is invalid")
    private_network = networks.get("v2_private")
    if (
        not isinstance(private_network, dict)
        or private_network.get("name") != f"{project}_v2_private"
        or private_network.get("internal") is not True
    ):
        raise GuardFailure("V2 Network isolation is invalid")
    egress_network = networks.get("v2_api_egress")
    if (
        not isinstance(egress_network, dict)
        or egress_network.get("name") != f"{project}_v2_api_egress"
        or egress_network.get("driver") != "bridge"
        or egress_network.get("internal") is True
    ):
        raise GuardFailure("V2 Network isolation is invalid")
    expected_service_networks = {
        "api": {"v2_private"},
        "identity-mail-worker": {"v2_private", "v2_api_egress"},
        "admin": {"v2_private"},
        "postgres": {"v2_private"},
        "redis": {"v2_private"},
    }
    for service_name, expected_networks in expected_service_networks.items():
        if set(services[service_name].get("networks", {})) != expected_networks:
            raise GuardFailure("V2 Network isolation is invalid")
    serialized = json.dumps(config, sort_keys=True)
    if "tenant_id" in serialized or any(name in serialized for name in V1_VOLUMES):
        raise GuardFailure("Shared V1 or tenant configuration is prohibited")
    if values["V2_DB_DATABASE"] == "oripa":
        raise GuardFailure("V1 Database is prohibited")
    return config


def validate(
    repository: Path,
    compose_file: Path,
    env_file: Path,
    project: str,
    migration_path: str | None,
) -> dict[str, str]:
    repository = repository.resolve()
    validate_migration_path(repository, migration_path)
    values = parse_env_file(env_file)
    validate_values(values, project)
    validate_compose(repository, compose_file, env_file, project, values)
    return values


def migration_checksum(repository: Path) -> tuple[int, str]:
    files = sorted((repository / MIGRATION_PATH).glob("*.php"))
    digests = sorted(hashlib.sha256(path.read_bytes()).hexdigest() for path in files)
    payload = ("\n".join(digests) + ("\n" if digests else "")).encode()
    return len(files), hashlib.sha256(payload).hexdigest()


def compose_exec(
    base: list[str],
    repository: Path,
    service: str,
    script: str,
    *,
    input_bytes: bytes | None = None,
) -> bytes:
    return run(
        base + ["exec", "-T", service, "sh", "-euc", script],
        cwd=repository,
        input_bytes=input_bytes,
    )


def migrate_fresh(base: list[str], repository: Path, one_shot: bool) -> None:
    prefix = ["run", "--rm", "--no-deps"] if one_shot else ["exec", "-T"]
    run(
        base
        + prefix
        + [
            "api",
            "php",
            "artisan",
            "migrate:fresh",
            f"--path={CONTAINER_MIGRATION_PATH}",
            "--no-interaction",
        ],
        cwd=repository,
        capture=False,
    )


def migration_status(base: list[str], repository: Path, one_shot: bool) -> None:
    prefix = ["run", "--rm", "--no-deps"] if one_shot else ["exec", "-T"]
    run(
        base
        + prefix
        + [
            "api",
            "php",
            "artisan",
            "migrate:status",
            f"--path={CONTAINER_MIGRATION_PATH}",
            "--no-interaction",
        ],
        cwd=repository,
        capture=False,
    )


def rollback_and_reapply_latest(
    base: list[str], repository: Path, one_shot: bool
) -> str:
    prefix = ["run", "--rm", "--no-deps"] if one_shot else ["exec", "-T"]
    latest = sorted((repository / MIGRATION_PATH).glob("*.php"))[-1].name
    forward_only_messages = {
        "2026_12_14_000123_add_grade_label_to_draw_results.php": "Retain recorded draw grades and use a forward correction.",
        "2026_12_15_000124_add_current_gacha_effect_series.php": "Retain the current Gacha effect series and use a forward correction.",
        "2026_12_14_000122_add_version_prize_display_and_effect_series.php": "Retain version prize display history and use a forward correction.",
        "2026_11_24_000119_create_v2_user_conversion_events.php": "Retain conversion evidence and use a forward correction.",
        "2026_11_27_000120_add_v2_stripe_checkout.php": "Retain Stripe checkout and progress history and use a forward correction.",
        "2026_12_02_000121_add_stripe_attempt_link_display.php": "Retain the Stripe attempt request snapshot and use a forward correction.",
        "2026_12_18_000126_add_game_gachas.php": "Retain game releases and use a forward correction.",
        "2026_12_19_000127_add_game_rounds.php": "Retain game rounds and use a forward correction.",
        "2026_12_19_000128_add_game_catalog.php": "Retain game catalog records and use a forward correction.",
        "2026_12_15_000125_add_gacha_purchase_rights.php": "Purchase rights require a forward-only correction.",
        "2026_11_20_000118_add_v2_line_quota_initial_origin.php": "Forward-only LINE initial quota migration.",
        "2026_11_20_000117_add_v2_line_quota_system_actor.php": "Forward-only LINE quota actor migration.",
        "2026_11_17_000116_add_v2_line_friend_id_staging.php": "Forward-only migration; retain D7 aggregate progress.",
        "2026_11_17_000115_add_v2_line_chat_and_templates.php": "Forward-only migration; retain LINE chat history.",
        "2026_11_16_000114_add_v2_line_delivery_management.php": "Forward-only LINE management migration",
        "2026_11_16_000113_add_v2_line_automated_notifications.php": "Forward-only migration; retain automated notification history.",
        "2026_11_16_000112_add_v2_line_quota_ledger.php": "Forward-only LINE quota migration.",
        "2026_11_16_000111_add_v2_line_deliveries.php": "Forward-only LINE delivery migration",
        "2026_11_15_000110_add_v2_line_recovered_friends.php": "Forward-only LINE recovered friend migration",
        "2026_11_10_000108_add_v2_line_bot_management.php": "Forward-only LINE bot management migration",
        "2026_11_11_000109_separate_v2_line_bot_auth_revision.php": "Forward-only LINE bot authentication revision migration",
        "2026_11_05_000107_add_v2_line_subject_vault.php": "Forward-only LINE encrypted identity migration",
        "2026_10_28_000101_add_v2_account_closure.php": "Account closure history is retained; use a forward correction.",
        "2026_10_29_000103_scope_v2_prelaunch_protected_history.php": "Protected prelaunch history scope requires a forward-only migration.",
        "2026_11_04_000105_add_v2_exchange_only_prizes.php": "Exchange-only prize rights require a forward correction migration.",
        "2026_11_04_000106_add_v2_banner_model_numbers.php": "Banner model numbers require a forward correction migration.",
        "2026_11_02_000104_add_v2_member_rank_cumulative.php": "Cumulative member rank history requires a forward-only migration.",
        "2026_10_29_000102_bind_v2_prelaunch_history_scope.php": "Prelaunch history approval requires a forward-only migration.",
        "2026_10_28_000100_bind_v2_prelaunch_payment_classifications.php": "Prelaunch classification authority requires a forward-only migration.",
        "2026_10_26_000099_add_v2_payment_common_foundation.php": "Payment classifications, progress and receipts require a forward-only migration.",
        "2026_10_22_000097_add_v2_member_rank_prelaunch_activation.php": "Prelaunch activation authority requires a forward-only migration.",
        "2026_10_23_000098_add_v2_shipping_minimum_points.php": "Shipping minimum settings and snapshots require a forward-only migration.",
        "2026_10_22_000096_enable_v2_login_gacha_conditions.php": "Login Gacha eligibility requires a forward-only correction.",
        "2026_10_22_000095_add_v2_gacha_purchase_conditions.php": "Gacha purchase conditions and Draw snapshots are forward-only.",
        "2026_10_20_000094_add_v2_member_rank_payment_adjustments.php": "Member rank payment adjustments require a forward-only migration.",
        "2026_10_16_000087_create_v2_pre_registration.php": "Pre-registration history requires a forward-only migration.",
        "2026_10_16_000088_create_v2_member_rank_settings.php": "Member rank settings history requires a forward-only migration.",
        "2026_10_16_000089_create_v2_member_rank_accounting.php": "Member rank accounting history requires a forward-only migration.",
        "2026_10_16_000090_add_v2_member_rank_monthly_judgment.php": "Member rank monthly judgment requires a forward-only migration.",
        "2026_10_17_000091_add_v2_member_rank_admin_operations.php": "Member rank admin operations require a forward-only migration.",
        "2026_10_17_000092_create_v2_member_rank_purchase_bonuses.php": "Member rank purchase history requires a forward-only migration.",
        "2026_10_18_000093_add_v2_member_rank_gacha_conditions.php": "Member rank Gacha conditions and Draw snapshots are forward-only.",
        "2026_10_14_000085_create_v2_notion_inventory_sync.php": "Notion sync history requires a forward correction migration.",
        "2026_10_15_000086_add_v2_rank_video_sets.php": "Rank video sets require a forward correction migration.",
        "2026_10_11_000082_create_v2_banner_imports.php": "Banner import history requires a forward correction migration.",
        "2026_10_12_000083_add_v2_signup_sms_gate.php": "Signup SMS qualification requires a forward correction migration.",
        "2026_10_13_000084_create_v2_banner_asset_operations.php": "Banner asset operations require a forward correction migration.",
        "2026_10_05_000080_create_v2_gacha_notice_defaults.php": "Gacha notice defaults require a forward correction migration.",
        "2026_10_06_000081_add_v2_prize_banner_external_ids.php": "External IDs require a forward correction migration.",
        "2026_10_05_000079_add_v2_rank_video_default.php": "Rank video defaults require a forward correction migration.",
        "2026_10_03_000077_add_v2_shipping_only_prizes.php": "Shipping-only prize rights require a forward correction migration.",
        "2026_10_04_000078_add_v2_login_gachas.php": "Login eligibility, rates and Draw history require a forward correction migration.",
    }
    if latest in forward_only_messages:
        before = migration_rows(base, repository)
        schema_before = normalize_schema_dump(schema_dump(base, repository))
        exception_class = (
            "RuntimeException"
            if latest in {"2026_11_20_000118_add_v2_line_quota_initial_origin.php", "2026_11_20_000117_add_v2_line_quota_system_actor.php", "2026_11_17_000116_add_v2_line_friend_id_staging.php", "2026_11_17_000115_add_v2_line_chat_and_templates.php", "2026_11_16_000114_add_v2_line_delivery_management.php", "2026_11_16_000113_add_v2_line_automated_notifications.php", "2026_11_16_000112_add_v2_line_quota_ledger.php", "2026_11_16_000111_add_v2_line_deliveries.php", "2026_11_15_000110_add_v2_line_recovered_friends.php", "2026_11_11_000109_separate_v2_line_bot_auth_revision.php", "2026_11_10_000108_add_v2_line_bot_management.php", "2026_11_05_000107_add_v2_line_subject_vault.php",
                          "2026_10_18_000093_add_v2_member_rank_gacha_conditions.php",
                          "2026_10_20_000094_add_v2_member_rank_payment_adjustments.php"}
            else "LogicException"
        )
        verification = (
            "$migration = require 'database/migrations-v2/" + latest + "'; "
            "try { $migration->down(); exit(1); } "
            "catch (" + exception_class + " $error) { "
            "if ($error->getMessage() !== '" + forward_only_messages[latest] + "') { exit(2); } "
            "echo 'FORWARD_ONLY_REJECTION_PASS'; }"
        )
        output = run(base + prefix + ["api", "php", "-r", "require 'vendor/autoload.php'; " + verification], cwd=repository)
        if output.strip() != b"FORWARD_ONLY_REJECTION_PASS":
            raise GuardFailure("Forward-only migration rollback rejection failed")
        if before != migration_rows(base, repository) or schema_before != normalize_schema_dump(schema_dump(base, repository)):
            raise GuardFailure("Forward-only migration verification changed the database")
        return "FORWARD_ONLY_REJECTION_PASS"
    run(
        base
        + prefix
        + [
            "api",
            "php",
            "artisan",
            "migrate:rollback",
            f"--path={CONTAINER_MIGRATION_PATH}",
            "--step=1",
            "--no-interaction",
        ],
        cwd=repository,
        capture=False,
    )
    run(
        base
        + prefix
        + [
            "api",
            "php",
            "artisan",
            "migrate",
            f"--path={CONTAINER_MIGRATION_PATH}",
            "--no-interaction",
        ],
        cwd=repository,
        capture=False,
    )

    return "PASS"


def schema_inventory(base: list[str], repository: Path) -> list[str]:
    output = compose_exec(
        base,
        repository,
        "postgres",
        'PGPASSWORD="$POSTGRES_PASSWORD" psql --tuples-only --no-align '
        '--host postgres --port 5432 --username "$POSTGRES_USER" '
        '--dbname "$POSTGRES_DB" --command '
        "\"SELECT schemaname || '.' || tablename FROM pg_tables "
        "WHERE schemaname NOT IN ('pg_catalog', 'information_schema') "
        'ORDER BY schemaname, tablename;\"',
    )
    return [line for line in output.decode().splitlines() if line]


def migration_rows(base: list[str], repository: Path) -> bytes:
    return compose_exec(
        base,
        repository,
        "postgres",
        'PGPASSWORD="$POSTGRES_PASSWORD" psql --tuples-only --no-align '
        '--host postgres --port 5432 --username "$POSTGRES_USER" '
        '--dbname "$POSTGRES_DB" --command '
        '"SELECT migration || \':\' || batch FROM migrations ORDER BY id;"',
    )


def task_marker(task_id: str) -> str:
    if task_id == "ACCOUNT-CLOSURE-20261028":
        return "accountclosure"
    if task_id == "SHIPPINGMIN-20261023":
        return "shippingmin20261023"
    marker = re.sub(r"[^a-z0-9]+", "", task_id.lower())
    if not re.fullmatch(r"(?:mig[0-9]{3}[a-z]?|agency00[123]|agency004a)", marker):
        raise GuardFailure("Task ID marker is invalid")
    return marker


def require_database_markers(args: argparse.Namespace) -> None:
    if bool(args.task_id) is not bool(args.purpose):
        raise GuardFailure(
            "Task ID and Database purpose markers must be provided together"
        )


def assert_database_target(
    base: list[str],
    repository: Path,
    values: dict[str, str],
    task_id: str,
    purpose: str,
    expected_migrations: str,
) -> dict[str, Any]:
    if purpose not in {"v2-persistent", "v2-task-ephemeral"}:
        raise GuardFailure("Database purpose marker is invalid")
    marker = task_marker(task_id)
    project = values["COMPOSE_PROJECT_NAME"]
    database = values["V2_DB_DATABASE"]
    if purpose == "v2-task-ephemeral" and (
        marker not in re.sub(r"[^a-z0-9]+", "", project.lower())
        or marker not in re.sub(r"[^a-z0-9]+", "", database.lower())
    ):
        raise GuardFailure("Task ID does not match the isolated Database target")
    identity = compose_exec(
        base,
        repository,
        "postgres",
        'PGPASSWORD="$POSTGRES_PASSWORD" psql --tuples-only --no-align '
        '--host postgres --port 5432 --username "$POSTGRES_USER" '
        '--dbname "$POSTGRES_DB" --command '
        "\"SELECT current_database() || '|' || current_schema() || '|' || "
        "inet_server_port()::text;\"",
    ).decode("utf-8").strip()
    parts = identity.split("|")
    if parts != [database, "public", values["V2_DB_PORT"]]:
        raise GuardFailure("Actual Database target does not match the declared target")
    if values["V2_APP_ENV"] not in ALLOWED_ENVIRONMENTS:
        raise GuardFailure("Application Environment marker is invalid")
    migration_table_exists = compose_exec(
        base,
        repository,
        "postgres",
        'PGPASSWORD="$POSTGRES_PASSWORD" psql --tuples-only --no-align '
        '--host postgres --port 5432 --username "$POSTGRES_USER" '
        '--dbname "$POSTGRES_DB" --command '
        "\"SELECT to_regclass('public.migrations') IS NOT NULL;\"",
    ).decode("utf-8").strip()
    rows = ""
    if migration_table_exists == "t":
        rows = compose_exec(
            base,
            repository,
            "postgres",
            'PGPASSWORD="$POSTGRES_PASSWORD" psql --tuples-only --no-align '
            '--host postgres --port 5432 --username "$POSTGRES_USER" '
            '--dbname "$POSTGRES_DB" --command '
            '"SELECT COALESCE(string_agg(migration, \',\' ORDER BY migration), '
            "'') FROM migrations;\"",
        ).decode("utf-8").strip()
    elif migration_table_exists != "f":
        raise GuardFailure("Migration Table target probe is invalid")
    actual = [] if rows == "" else rows.split(",")
    repository_migrations = sorted(
        path.stem for path in (repository / MIGRATION_PATH).glob("*.php")
    )
    if expected_migrations == "empty":
        valid = actual == []
    elif expected_migrations == "repository":
        valid = actual == repository_migrations
    elif expected_migrations == "empty-or-repository":
        valid = actual in ([], repository_migrations)
    else:
        raise GuardFailure("Expected Migration set marker is invalid")
    if not valid:
        raise GuardFailure("Actual Migration set does not match the expected V2 set")

    return {
        "purpose": purpose,
        "task_id": task_id,
        "database_host": values["V2_DB_HOST"],
        "database_port": values["V2_DB_PORT"],
        "database_name": database,
        "schema": "public",
        "application_environment": values["V2_APP_ENV"],
        "migration_set": expected_migrations,
        "status": "PASS",
    }


def validate_schema_inventory(inventory: list[str]) -> None:
    if inventory != EXPECTED_V2_SCHEMA_INVENTORY:
        raise GuardFailure("Unexpected V2 schema inventory")


def run_identity_tests(
    base: list[str], repository: Path, one_shot: bool
) -> None:
    prefix = ["run", "--rm", "--no-deps"] if one_shot else ["exec", "-T"]
    run(
        base
        + prefix
        + [
            "api",
            "php",
            "-d",
            "memory_limit=512M",
            "vendor/bin/phpunit",
            "--configuration",
            "phpunit.v2.xml",
        ],
        cwd=repository,
        capture=False,
    )


def run_draw_load_tests(base: list[str], repository: Path) -> None:
    run(
        base
        + [
            "exec",
            "-T",
            "-e",
            "V2_DRAW_LOAD_TEST=1",
            "api",
            "vendor/bin/phpunit",
            "--configuration",
            "phpunit.v2.xml",
            "--filter",
            "ZDrawConcurrencyLoadTest",
        ],
        cwd=repository,
        capture=False,
    )


def run_qa_draw_load_tests(base: list[str], repository: Path) -> None:
    run(
        base
        + [
            "exec",
            "-T",
            "-e",
            "V2_QA_DRAW_LOAD_TEST=1",
            "api",
            "vendor/bin/phpunit",
            "--configuration",
            "phpunit.v2.xml",
            "--filter",
            "ZQaDrawConcurrencyLoadTest",
        ],
        cwd=repository,
        capture=False,
    )


def run_reporting_performance_tests(base: list[str], repository: Path) -> None:
    run(
        base
        + [
            "exec",
            "-T",
            "-e",
            "V2_REPORTING_PERFORMANCE_TEST=1",
            "api",
            "vendor/bin/phpunit",
            "--configuration",
            "phpunit.v2.xml",
            "--filter",
            "ZReportingExportPerformanceTest",
        ],
        cwd=repository,
        capture=False,
    )


def run_content_contact_performance_tests(
    base: list[str], repository: Path
) -> dict[str, Any]:
    output = run(
        base
        + [
            "exec",
            "-T",
            "-e",
            "V2_CONTENT_CONTACT_PERFORMANCE_TEST=1",
            "api",
            "vendor/bin/phpunit",
            "--configuration",
            "phpunit.v2.xml",
            "--filter",
            "ZContentContactPerformanceTest",
        ],
        cwd=repository,
    )
    marker = "MIG056_CONTENT_CONTACT_PERFORMANCE="
    for line in output.decode("utf-8", errors="replace").splitlines():
        if marker not in line:
            continue
        metrics = json.loads(line.split(marker, 1)[1])
        if not isinstance(metrics, dict):
            break
        return metrics
    raise GuardFailure("Content Contact performance evidence marker is missing")


def schema_dump(base: list[str], repository: Path) -> bytes:
    return compose_exec(
        base,
        repository,
        "postgres",
        'pg_dump --schema-only --no-owner --no-privileges '
        '--username "$POSTGRES_USER" --dbname "$POSTGRES_DB"',
    )


def normalize_schema_dump(value: bytes) -> bytes:
    lines = []
    for line in value.decode("utf-8").splitlines():
        if line.startswith("\\restrict "):
            line = "\\restrict <normalized>"
        elif line.startswith("\\unrestrict "):
            line = "\\unrestrict <normalized>"
        lines.append(line)
    return ("\n".join(lines) + "\n").encode("utf-8")


def backup_database(base: list[str], repository: Path) -> bytes:
    return compose_exec(
        base,
        repository,
        "postgres",
        'pg_dump --format=custom --no-owner --no-privileges '
        '--username "$POSTGRES_USER" --dbname "$POSTGRES_DB"',
    )


def restore_database(base: list[str], repository: Path, backup: bytes) -> None:
    compose_exec(
        base,
        repository,
        "postgres",
        'pg_restore --exit-on-error --no-owner --no-privileges '
        '--username "$POSTGRES_USER" --dbname "$POSTGRES_DB"',
        input_bytes=backup,
    )


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.chmod(temporary, 0o600)
    temporary.replace(path)
    os.chmod(path, 0o600)


def create_env_file(path: Path, project: str, environment: str, suffix: str) -> None:
    validate_project(project)
    if environment not in ALLOWED_ENVIRONMENTS:
        raise GuardFailure("Production or unexpected environment is prohibited")
    if path.exists() or path.is_symlink():
        raise GuardFailure("Env File already exists")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    database_suffix = re.sub(r"[^a-z0-9]+", "_", suffix.lower()).strip("_")
    values = {
        "COMPOSE_PROJECT_NAME": project,
        "V2_APP_ENV": environment,
        "V2_APP_KEY": "base64:" + base64.b64encode(secrets.token_bytes(32)).decode(),
        "V2_AUDIT_HMAC_KEY": "base64:"
        + base64.b64encode(secrets.token_bytes(32)).decode(),
        "V2_PII_CORRELATION_KEY": "base64:"
        + base64.b64encode(secrets.token_bytes(32)).decode(),
        "V2_DB_HOST": "postgres",
        "V2_DB_PORT": "5432",
        "V2_DB_DATABASE": f"oripa_v2_{database_suffix}",
        "V2_DB_USERNAME": f"oripa_v2_{database_suffix}_user",
        "V2_DB_PASSWORD": secrets.token_urlsafe(36),
        "V2_REDIS_HOST": "redis",
        "V2_REDIS_PORT": "6379",
        "V2_REDIS_PASSWORD": secrets.token_urlsafe(36),
    }
    path.write_text(
        "".join(f"{key}={value}\n" for key, value in values.items()),
        encoding="utf-8",
    )
    os.chmod(path, 0o600)


def project_resources(kind: str, project: str, repository: Path) -> list[str]:
    output = run(
        [
            "docker",
            kind,
            "ls",
            "--filter",
            f"label=com.docker.compose.project={project}",
            "--format",
            "{{.Name}}",
        ],
        cwd=repository,
    )
    return [line for line in output.decode().splitlines() if line]


def cleanup_project(base: list[str], project: str, repository: Path) -> None:
    run(base + ["down", "--remove-orphans"], cwd=repository, capture=False)
    volumes = project_resources("volume", project, repository)
    for volume in volumes:
        if not volume.startswith(project + "_") or volume in V1_VOLUMES:
            raise GuardFailure("Refusing to remove an unscoped Volume")
        run(["docker", "volume", "rm", volume], cwd=repository, capture=False)
    if project_resources("network", project, repository):
        raise GuardFailure("Task Network cleanup failed")
    if project_resources("volume", project, repository):
        raise GuardFailure("Task Volume cleanup failed")
    containers = run(
        [
            "docker",
            "ps",
            "-a",
            "--filter",
            f"label=com.docker.compose.project={project}",
            "--format",
            "{{.Names}}",
        ],
        cwd=repository,
    )
    if containers.strip():
        raise GuardFailure("Task Container cleanup failed")


def run_persistent(args: argparse.Namespace) -> dict[str, Any]:
    require_database_markers(args)
    repository = Path(args.repository).resolve()
    compose_file = (repository / args.compose_file).resolve()
    env_file = Path(args.env_file).resolve()
    values = validate(
        repository, compose_file, env_file, args.project, args.migration_path
    )
    base = compose_command(repository, compose_file, env_file, args.project)
    run(base + ["up", "--detach", "--wait", "postgres", "redis"], cwd=repository)
    if args.task_id and args.purpose:
        assert_database_target(
            base,
            repository,
            values,
            args.task_id,
            args.purpose,
            "empty-or-repository",
        )
    run(base + ["build", "api"], cwd=repository, capture=False)
    migrate_fresh(base, repository, one_shot=True)
    if args.task_id and args.purpose:
        assert_database_target(
            base, repository, values, args.task_id, args.purpose, "repository"
        )
    migrate_fresh(base, repository, one_shot=True)
    if args.task_id and args.purpose:
        assert_database_target(
            base, repository, values, args.task_id, args.purpose, "repository"
        )
    rollback_verification = rollback_and_reapply_latest(base, repository, one_shot=True)
    migration_status(base, repository, one_shot=True)
    run_identity_tests(base, repository, one_shot=True)
    inventory = schema_inventory(base, repository)
    validate_schema_inventory(inventory)
    migration_count, migration_set = migration_checksum(repository)
    evidence = {
        "schema_version": "1.0",
        "created_at": utc_now(),
        "project": args.project,
        "environment": values["V2_APP_ENV"],
        "migration_path": MIGRATION_PATH,
        "migration_file_count": migration_count,
        "migration_set_sha256": migration_set,
        "migrate_fresh_runs": 2,
        "latest_migration_rollback_reapply": rollback_verification,
        "migration_status": "PASS",
        "identity_tests": "PASS",
        "schema_inventory": inventory,
        "postgres_health": "PASS",
        "redis_health": "PASS",
        "host_ports_published": False,
    }
    write_json(Path(args.evidence_dir) / "persistent-result.json", evidence)
    return evidence


def run_smoke(args: argparse.Namespace) -> dict[str, Any]:
    started = time.time()
    boundary = started
    stages = {}

    def finish(stage):
        nonlocal boundary
        end = time.time()
        stages[stage] = {"start": boundary, "end": end, "seconds": round(end - boundary, 3)}
        if args.shard is not None:
            print(json.dumps({"shard": args.shard, "stage": stage, **stages[stage]}), flush=True)
        boundary = end

    require_database_markers(args)
    repository = Path(args.repository).resolve()
    compose_file = (repository / args.compose_file).resolve()
    evidence_dir = Path(args.evidence_dir).resolve()
    evidence_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(evidence_dir, 0o700)
    source_project = args.project_prefix + "-source"
    restore_project = args.project_prefix + "-restore"
    with tempfile.TemporaryDirectory(prefix="v2-db-") as temporary:
        temporary_path = Path(temporary)
        source_env = temporary_path / "source.env"
        restore_env = temporary_path / "restore.env"
        suffix = task_marker(args.task_id) if args.task_id else "ci"
        create_env_file(source_env, source_project, "testing", suffix + "_source")
        create_env_file(restore_env, restore_project, "testing", suffix + "_restore")
        validate(
            repository,
            compose_file,
            source_env,
            source_project,
            args.migration_path,
        )
        validate(
            repository,
            compose_file,
            restore_env,
            restore_project,
            args.migration_path,
        )
        source_base = compose_command(
            repository, compose_file, source_env, source_project
        )
        restore_base = compose_command(
            repository, compose_file, restore_env, restore_project
        )
        source_started = False
        restore_started = False
        finish("guard")
        try:
            source_started = True
            run(
                source_base
                + [
                    "up",
                    "--detach",
                    "--wait",
                    "--build",
                    "api",
                    "admin",
                    "postgres",
                    "redis",
                ],
                cwd=repository,
                capture=False,
            )
            finish("build_startup")
            if args.task_id and args.purpose:
                assert_database_target(
                    source_base,
                    repository,
                    parse_env_file(source_env),
                    args.task_id,
                    args.purpose,
                    "empty",
                )
            migrate_fresh(source_base, repository, one_shot=False)
            if args.task_id and args.purpose:
                assert_database_target(
                    source_base,
                    repository,
                    parse_env_file(source_env),
                    args.task_id,
                    args.purpose,
                    "repository",
                )
            migrate_fresh(source_base, repository, one_shot=False)
            rollback_verification = rollback_and_reapply_latest(
                source_base, repository, one_shot=False
            )
            migration_status(source_base, repository, one_shot=False)
            finish("migration")
            if args.shard is None:
                run_identity_tests(source_base, repository, one_shot=False)
            else:
                from v2_shards import execute
                try:
                    report = execute(run, source_base, repository, args.shard)
                except (GuardFailure, ValueError, KeyError) as error:
                    # Raw PHPUnit output can contain dataset labels or assertion payloads.
                    raise GuardFailure(f"PHPUnit shard validation failed ({type(error).__name__})") from None
            finish("full_v2")
            run_draw_load_tests(source_base, repository)
            run_qa_draw_load_tests(source_base, repository)
            run_reporting_performance_tests(source_base, repository)
            content_contact_performance = run_content_contact_performance_tests(
                source_base, repository
            )
            finish("load_performance")
            run(
                source_base
                + [
                    "exec",
                    "-T",
                    "api",
                    "curl",
                    "--fail",
                    "--silent",
                    "http://localhost:8000/api/health",
                ],
                cwd=repository,
            )
            run(
                source_base
                + [
                    "exec",
                    "-T",
                    "admin",
                    "wget",
                    "--quiet",
                    "--output-document=-",
                    "http://127.0.0.1:3000/api/health",
                ],
                cwd=repository,
            )
            finish("health")
            source_inventory = schema_inventory(source_base, repository)
            validate_schema_inventory(source_inventory)
            source_schema_raw = schema_dump(source_base, repository)
            source_schema = normalize_schema_dump(source_schema_raw)
            source_rows = migration_rows(source_base, repository)
            backup = backup_database(source_base, repository)
            backup_path = evidence_dir / "v2-identity-database.dump"
            backup_path.write_bytes(backup)
            os.chmod(backup_path, 0o600)

            restore_started = True
            run(
                restore_base + ["up", "--detach", "--wait", "postgres", "redis"],
                cwd=repository,
                capture=False,
            )
            if args.task_id and args.purpose:
                assert_database_target(
                    restore_base,
                    repository,
                    parse_env_file(restore_env),
                    args.task_id,
                    args.purpose,
                    "empty",
                )
            restore_database(restore_base, repository, backup)
            restore_inventory = schema_inventory(restore_base, repository)
            restore_schema_raw = schema_dump(restore_base, repository)
            restore_schema = normalize_schema_dump(restore_schema_raw)
            restore_rows = migration_rows(restore_base, repository)
            source_schema_path = evidence_dir / "source-schema.sql"
            restore_schema_path = evidence_dir / "restore-schema.sql"
            source_schema_path.write_bytes(source_schema_raw)
            restore_schema_path.write_bytes(restore_schema_raw)
            os.chmod(source_schema_path, 0o600)
            os.chmod(restore_schema_path, 0o600)
            if source_inventory != restore_inventory:
                raise GuardFailure("Backup restore schema inventory mismatch")
            if source_schema != restore_schema:
                raise GuardFailure("Backup restore schema checksum mismatch")
            if source_rows != restore_rows:
                raise GuardFailure("Backup restore migration checksum mismatch")
            migration_count, migration_set = migration_checksum(repository)
            evidence = {
                "schema_version": "1.0",
                "created_at": utc_now(),
                "source_project": source_project,
                "restore_project": restore_project,
                "migration_path": MIGRATION_PATH,
                "migration_file_count": migration_count,
                "migration_set_sha256": migration_set,
                "migrate_fresh_runs": 2,
                "latest_migration_rollback_reapply": rollback_verification,
                "migration_status": "PASS",
                "identity_tests": "PASS",
                "draw_load_tests": "PASS",
                "qa_draw_load_tests": "PASS",
                "reporting_performance_tests": "PASS",
                "content_contact_performance_tests": "PASS",
                "content_contact_performance": content_contact_performance,
                "schema_inventory": source_inventory,
                "source_schema_sha256": sha256(source_schema),
                "restore_schema_sha256": sha256(restore_schema),
                "source_migration_rows_sha256": sha256(source_rows),
                "restore_migration_rows_sha256": sha256(restore_rows),
                "backup_sha256": sha256(backup),
                "backup_restore_match": True,
                "api_health": "PASS",
                "admin_health": "PASS",
                "postgres_health": "PASS",
                "redis_health": "PASS",
                "host_ports_published": False,
            }
            write_json(evidence_dir / "ephemeral-result.json", evidence)
            finish("backup_restore")
        finally:
            if restore_started:
                cleanup_project(restore_base, restore_project, repository)
            if source_started:
                cleanup_project(source_base, source_project, repository)
        finish("cleanup")
        if args.shard is not None:
            report.update(smoke_complete=True, stages=stages,
                          migration_set=evidence["migration_set_sha256"],
                          migration_count=evidence["migration_file_count"],
                          rollback=evidence["latest_migration_rollback_reapply"],
                          runner={"os": os.getenv("ImageOS"), "image": os.getenv("ImageVersion"),
                                  "cpu": os.cpu_count(), "memory_bytes": os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")},
                          total={"start": started, "end": boundary, "seconds": round(boundary - started, 3)})
            write_json(evidence_dir / f"shard-{args.shard}.json", report)
        evidence["resource_cleanup"] = "PASS"
        write_json(evidence_dir / "ephemeral-result.json", evidence)
        return evidence


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in ("init-env", "validate", "assert-target", "persistent"):
        command = subparsers.add_parser(name)
        command.add_argument("--repository", required=True)
        command.add_argument("--compose-file", default="docker-compose.v2.yml")
        command.add_argument("--env-file", required=True)
        command.add_argument("--project", required=True)
        command.add_argument("--migration-path", required=True)
        command.add_argument("--task-id")
        command.add_argument(
            "--purpose",
            choices=["v2-persistent", "v2-task-ephemeral"],
        )
        if name == "persistent":
            command.add_argument("--evidence-dir", required=True)
        if name == "assert-target":
            command.add_argument(
                "--expected-migrations",
                required=True,
                choices=["empty", "repository", "empty-or-repository"],
            )
    smoke = subparsers.add_parser("smoke")
    smoke.add_argument("--repository", required=True)
    smoke.add_argument("--compose-file", default="docker-compose.v2.yml")
    smoke.add_argument("--project-prefix", required=True)
    smoke.add_argument("--migration-path", required=True)
    smoke.add_argument("--evidence-dir", required=True)
    smoke.add_argument("--task-id")
    smoke.add_argument("--shard", type=int, choices=range(5),
                       help="CI partition 1-4, or 0 for the full serial comparison with JUnit")
    smoke.add_argument(
        "--purpose",
        choices=["v2-persistent", "v2-task-ephemeral"],
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        repository = Path(args.repository).resolve()
        if args.command == "init-env":
            require_database_markers(args)
            validate_migration_path(repository, args.migration_path)
            create_env_file(
                Path(args.env_file),
                args.project,
                "local",
                task_marker(args.task_id) if args.task_id else "dev",
            )
            result = {
                "status": "created",
                "path": str(Path(args.env_file)),
                "owner": "root:root" if Path(args.env_file).stat().st_uid == 0 else "current",
                "mode": oct(stat.S_IMODE(Path(args.env_file).stat().st_mode)),
            }
        elif args.command == "validate":
            validate(
                repository,
                (repository / args.compose_file).resolve(),
                Path(args.env_file).resolve(),
                args.project,
                args.migration_path,
            )
            result = {"status": "PASS", "project": args.project}
        elif args.command == "assert-target":
            require_database_markers(args)
            values = validate(
                repository,
                (repository / args.compose_file).resolve(),
                Path(args.env_file).resolve(),
                args.project,
                args.migration_path,
            )
            result = assert_database_target(
                compose_command(
                    repository,
                    (repository / args.compose_file).resolve(),
                    Path(args.env_file).resolve(),
                    args.project,
                ),
                repository,
                values,
                args.task_id,
                args.purpose,
                args.expected_migrations,
            )
        elif args.command == "persistent":
            result = run_persistent(args)
        else:
            result = run_smoke(args)
    except GuardFailure as error:
        print(json.dumps({"status": "REJECTED", "reason": str(error)}))
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
