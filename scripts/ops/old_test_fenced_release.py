"""OLD Test ingress admission controlled by two root-owned permits on the proxy host."""
import hashlib
import json
import os
import re
from pathlib import Path
import time

import old_test_game as game
import old_test_host as host
from old_test_image_reports import prepared_image_evidence
import old_test_simple as simple
from old_test_simple_source import require


PREVIOUS_API = "808faac494194895026d2c1f1f7a101fc76a975c"
GRADE_API = "9a45b122141d34c70b0347ec81ea639d2e3a0095"
COMPOSER_TRANSITION = {
    PREVIOUS_API: "d11672fe051d4f9fa0eb8d6f90014597c47bb9e7",
    GRADE_API: "e6b1746b8409f18e43a85e542c61c0517c53e528",
}
GLIBC_RECIPE = "3938b34ae8a92b096cc9e3d4b69987fc3d36bd45b838ab0f34ba4c2b4a7ab54b"
PRE_CHARGE_API = "e701bd6ac46d213f598672e626dc6c297caea09b"
CHARGE_API = "7102daca526a3f2ce3bf23ccf16b90b0ddde0025"
CHARGE_SITE = "3a4bf6f057c906a0097ccf2a42c2d21d41f7edfb"
CHARGE_CONTRACT = "a9741dcd5e5eb0d36a038b0d7311efb6febb6f60f4145763acdf94996bd1cb4f"
CHARGE_MIGRATION = "2026_12_15_000125_add_gacha_purchase_rights.php"
CHARGE_BASE = "b6753e679a355bf51edece6e683a1c3be3c22618"
CHARGE_RECIPE = "cdc8089cb58ee8e7933820468469c46755331ff755ba563866bb5f357ef0fba3"
CHARGE_DOCKERFILE = "infra/docker/backend/Dockerfile"
CHARGE_TRANSITION = {
    PRE_CHARGE_API: "e6b1746b8409f18e43a85e542c61c0517c53e528",
    CHARGE_API: "b573128c4244c8a3b5654db37d7064f67f01cdb7",
}


def charge_pins(site, source):
    """Only the registered, squash-merged security successor can inherit the #780 writer proof."""
    if source == CHARGE_API:
        return CHARGE_TRANSITION
    from old_test_php_authority import checked
    reason = "charge_security_source_changed"
    require(simple.SHA.fullmatch(source) and site.get("php_gate", {}).get("recipe"), reason)
    recipe = checked(site["php_gate"]["recipe"])
    require(recipe["source_sha"] == source and recipe["source_recipe_path"] == CHARGE_DOCKERFILE
            and recipe["source_recipe_sha256"] == CHARGE_RECIPE, reason)
    def git(*args):
        return host.run(["/usr/bin/git", "--no-replace-objects", "-C",
                         site["database"]["source_repository"], *args])
    require(git("show", "-s", "--format=%P", source).decode().strip() == CHARGE_BASE, reason)
    paths = set(git("diff", "--name-only", "--no-renames", CHARGE_BASE, source).decode().splitlines())
    require(paths == {CHARGE_DOCKERFILE, "worklogs/new_ver_main.md",
                      "scripts/ops/old_test_fenced_release.py", "scripts/ops/old_test_contract_enrollment.py",
                      "tests/ops/test_old_test_fenced_release.py", "tests/ops/test_old_test_contract_enrollment.py"}
            and git("ls-tree", source, "--", CHARGE_DOCKERFILE).startswith(b"100644 blob ")
            and hashlib.sha256(git("show", source + ":" + CHARGE_DOCKERFILE)).hexdigest() == CHARGE_RECIPE, reason)
    return {PRE_CHARGE_API: CHARGE_TRANSITION[PRE_CHARGE_API], source: CHARGE_TRANSITION[CHARGE_API]}


def writer_blob(name, registration, revision, site=None):
    if isinstance(registration, dict):
        require(name == "apps/api/composer.lock" and revision in registration, "shared_writer_compatibility_unknown")
        if registration not in (COMPOSER_TRANSITION, CHARGE_TRANSITION):
            from old_test_php_authority import checked
            require(site and site.get("php_gate", {}).get("recipe"), "shared_writer_compatibility_unknown")
            recipe = checked(site["php_gate"]["recipe"])
            successor = recipe["source_sha"]
            if recipe["source_recipe_sha256"] == CHARGE_RECIPE:
                require(registration == charge_pins(site, successor), "shared_writer_compatibility_unknown")
                return registration[revision]
            require(simple.SHA.fullmatch(successor) and successor not in COMPOSER_TRANSITION
                    and recipe["source_recipe_sha256"] == GLIBC_RECIPE
                    and registration == {PREVIOUS_API: COMPOSER_TRANSITION[PREVIOUS_API],
                                         successor: COMPOSER_TRANSITION[GRADE_API]},
                    "shared_writer_compatibility_unknown")
        return registration[revision]
    require(isinstance(registration, str) and simple.SHA.fullmatch(registration), "invalid_writer_input")
    return registration


def sync(directory):
    fd = os.open(directory, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class WriterFence:
    def __init__(self, plan, spec, journal, save, guard):
        self.plan, self.journal, self.save, self.guard = plan, journal, save, guard
        self.root = Path(spec["permit_directory"])
        for path in (*self.root.parents, self.root):
            simple.trusted(path, directory=True)
        self.permit = self.root / "deploy-open"
        self.human = self.root / "human-open"
        self.held = self.root / ("held-" + plan["session"])
        from old_test_ingress_check import check
        self.verify = check
        self.binding = simple.digest(plan)

    def check(self, phase):
        self.guard()
        require(self.verify(self.plan, self.journal, phase, self.guard) is True,
                "writer_fence_site_check_failed")

    def owned(self):
        require(self.held.is_file() and not self.permit.exists(), "writer_fence_ownership_changed")
        simple.trusted(self.held, private=True)
        stat = self.held.stat()
        require(self.journal["writer_fence"]["permit"] == [stat.st_dev, stat.st_ino],
                "writer_fence_permit_changed")

    def enter(self):
        state = self.journal.get("writer_fence")
        if state is not None:
            require(state["plan"] == self.binding, "writer_fence_plan_changed")
            if state.get("cancelling"):
                self.cancel_if_untouched()
                state = self.journal.get("writer_fence")
                require(state is None, "writer_fence_cancel_unknown")
            if state and "release_started_ns" in state:
                return
        # A pre-existing manual closure is never acquired as our own.
        if not self.held.exists():
            require(self.human.is_file(), "human_ingress_closed")
            simple.trusted(self.human, private=True)
            simple.trusted(self.permit, private=True)
            self.check("before")
            info = self.permit.stat()
            identity = [info.st_dev, info.st_ino]
            with prepared_image_evidence(self.plan, self.journal["assets"], self.guard) as check_security:
                if game.selected(self.plan, self.plan.get("migration", {}).get("files", [])):
                    from old_test_game_runtime import candidate

                    check_security()
                    candidate(self.plan, self.journal["assets"]["api"])
                    self.guard()
                if state is None:
                    state = {"plan": self.binding, "permit": identity, "start_ns": time.time_ns()}
                    self.journal["writer_fence"] = state
                    self.save(self.journal)
                require(state["permit"] == identity, "writer_fence_permit_changed")
                check_security()
                os.rename(self.permit, self.held)
                sync(self.root)
        self.owned()
        self.check("closed")

    def cancel_if_untouched(self):
        state = self.journal["writer_fence"]
        if "release_started_ns" in state and not state.get("cancelling"):
            return
        if any(not key.startswith("prepare-build/") for key in self.journal.get("completed", {})):
            return
        if not state.get("cancelling"):
            self.owned()
            self.check("unchanged")
            state["cancelling"] = True
            state["release_started_ns"] = time.time_ns()
            self.save(self.journal)
        self.release()
        self.journal["last_cancelled_fence"] = self.journal.pop("writer_fence")
        self.save(self.journal)

    def release(self):
        state = self.journal["writer_fence"]
        if "released_ns" in state:
            return
        if "release_started_ns" not in state:
            self.owned()
            self.check("accepted")
            state["release_started_ns"] = time.time_ns()
            self.save(self.journal)
        elif not self.permit.exists():
            # A crash can separate the durable intent from opening the route.
            self.owned()
            self.check("unchanged" if state.get("cancelling") else "accepted")
        self.guard()
        if not self.permit.exists():
            self.owned()
            os.link(self.held, self.permit)
            sync(self.root)
        simple.trusted(self.permit, private=True)
        st = self.permit.stat()
        require(state["permit"] == [st.st_dev, st.st_ino], "writer_fence_release_unknown")
        if self.held.exists():
            require(self.permit.samefile(self.held), "writer_fence_release_unknown")
            self.held.unlink()
            sync(self.root)
        # Human's separate permit stays under Human ownership, even if it was
        # withdrawn during our release. Never create it or undo application maintenance.
        self.check("released")
        state["released_ns"] = time.time_ns()
        state["duration_ns"] = state["released_ns"] - state["start_ns"]
        self.save(self.journal)


def select(plan, journal, save, guard):
    site = host.config(plan)
    spec = site["database"].get("writer_fence")
    source = plan["sources"].get(simple.PLATFORM, {}).get("sha")
    charge = (source == CHARGE_API and "api" in plan["targets"]) or CHARGE_MIGRATION in plan["migration"]["files"]
    if source and not charge and site.get("php_gate", {}).get("recipe"):
        from old_test_php_authority import checked
        recipe = checked(site["php_gate"]["recipe"])
        charge = recipe["source_sha"] == source and recipe["source_recipe_sha256"] == CHARGE_RECIPE
    if charge:
        # The old UI cannot label a new purchase-right denial. Keep both
        # public and Admin ingress closed until the new UI passes health.
        require(spec and set(plan["targets"]) == set(simple.SERVICES)
                and plan["sources"].get(simple.SITE, {}).get("sha") == CHARGE_SITE
                and plan["contract"] == "sha256:" + CHARGE_CONTRACT
                and plan["migration"]["files"] == [CHARGE_MIGRATION]
                and spec["unfenced_writer_inputs"].get("apps/api/composer.lock") == charge_pins(site, source),
                "charge_requires_integrated_fence")
    require(spec is not None or not plan["migration"]["files"], "writer_fence_scope_not_enrolled")
    if spec is None:
        return None
    require(simple.SESSION.fullmatch(plan["session"]), "invalid_session")
    files = plan["migration"]["files"]
    game_release = game.selected(plan, files)
    needs_fence = False
    if files:
        import old_test_migration_host as migration
        inventory = migration.files(site, source)
        for name in files:
            blob = inventory[name]
            if blob in site["database"]["reviewed_additions"]:
                definition = migration.classification(site, source, name, blob)
                require(definition.get("ingress") in ("online", "fence"), "migration_ingress_unclassified")
                needs_fence |= definition["ingress"] == "fence"
            else:
                # The existing classifier accepts only literal additive CREATE TABLE here.
                migration.classification(site, source, name, blob)
    require(not charge or needs_fence, "charge_requires_integrated_fence")
    selected = needs_fence or ("api" in plan["targets"] and source in spec.get("switch_sources", []))
    if selected:
        # Other virtual hosts stay online. Bind their reviewed writer code
        # and routes by git object so unrelated releases reuse the same proof.
        inputs = spec["unfenced_writer_inputs"]
        require(inputs and simple.SHA.fullmatch(source), "shared_writer_compatibility_unknown")
        current = host.container(site, "api")["Config"]["Labels"]["org.opencontainers.image.revision"]
        require(simple.SHA.fullmatch(current), "shared_writer_runtime_unknown")
        if game_release:
            game.transition(site, current)
        for name, registration in inputs.items():
            require(re.fullmatch(r"[A-Za-z0-9_./-]+", name) and not Path(name).is_absolute()
                    and ".." not in Path(name).parts, "invalid_writer_input")
            for revision in {source, current}:
                if game_release and name == game.ROUTE:
                    oid = game.ROUTES[revision]
                else:
                    oid = writer_blob(name, registration, revision, site)
                actual = host.run(["/usr/bin/git", "-C", site["database"]["source_repository"],
                                   "rev-parse", "--verify", revision + ":" + name])
                require(actual.decode().strip() == oid, "shared_writer_compatibility_unknown")
        require("prepare-evidence" in json.loads(host.checked_file(simple.BINDINGS, True))["operations"],
                "writer_fence_preparation_not_enrolled")
    if not selected:
        # A competing operation cannot switch underneath a paused fenced release.
        require((Path(spec["permit_directory"]) / "deploy-open").is_file(), "another_writer_fence_active")
        return None
    return WriterFence(plan, spec, journal, save, guard)
