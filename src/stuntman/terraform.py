"""Get a version of the code from Git, make it safe to rehearse, and read plans and state."""

import hashlib
import io
import json
import os
import re
import shlex
import subprocess
import tarfile
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any

import hcl2

from .config import FILE, Config, parse
from .emulator import ACCOUNT, ROOT, Emulator, image
from .errors import CouldNotRehearse
from .report import ApplyStep

VARIABLES = "stuntman.tfvars.json"
SETTINGS = {
    # Terraform stops here if the account is not the emulator's.
    "allowed_account_ids": [ACCOUNT],
    "s3_use_path_style": True,
    "max_retries": 1,
    "access_key": "test",
    "secret_key": "test",
    "token": None,
    "profile": None,
}


def git(repo: Path, *args: str) -> bytes:
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    if done.returncode:
        raise CouldNotRehearse(f"git {args[0]} failed: {done.stderr.decode().strip()}")
    return done.stdout


def commit(repo: Path, ref: str) -> str:
    try:
        return git(repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").decode().strip()
    except CouldNotRehearse as error:
        raise CouldNotRehearse(f"{ref} is not a commit, branch or tag in {repo}") from error


def read_config(repo: Path, sha: str, name: str) -> Config:
    """The settings of that commit. Only the default file may be missing."""
    listed = git(repo, "ls-tree", "--name-only", sha, "--", name)
    if not listed and name != FILE:
        raise CouldNotRehearse(f"{name} does not exist in {sha[:7]}")
    return parse(git(repo, "show", f"{sha}:{name}").decode() if listed else "")


class Version:
    """The files of one commit, in memory."""

    def __init__(self, repo: Path, sha: str, config: Config) -> None:
        self.folder = PurePosixPath(config.terraform)
        if self.folder.is_absolute() or ".." in self.folder.parts:
            raise CouldNotRehearse("terraform: must be a folder inside the repo")
        self.members: list[tuple[tarfile.TarInfo, bytes]] = []
        with tarfile.open(fileobj=io.BytesIO(git(repo, "archive", "--format=tar", sha))) as archive:
            for member in archive:
                file = archive.extractfile(member) if member.isfile() else None
                self.members.append((member, file.read() if file else b""))
        self.files = {PurePosixPath(m.name): data for m, data in self.members if m.isfile()}
        self.code = {
            path.name: data
            for path, data in self.files.items()
            if path.parent == self.folder and path.name.endswith((".tf", ".tf.json"))
        }
        self.config = config

    def add(self, name: str, data: bytes) -> None:
        member = tarfile.TarInfo(str(self.folder / name))
        member.size = len(data)
        self.members.append((member, data))

    def package(self, source: str) -> bytes:
        """The same content always gives the same zip, so unchanged code never looks changed."""
        path = self.folder / source
        found = {p.relative_to(path): d for p, d in self.files.items() if path in p.parents}
        if path in self.files:
            found = {PurePosixPath(path.name): self.files[path]}
        if not found:
            raise CouldNotRehearse(f"packages: {source} does not exist in {self.folder}")
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as archive:
            for name in sorted(found):
                entry = zipfile.ZipInfo(str(name))  # Always dated 1980.
                entry.external_attr = 0o644 << 16
                archive.writestr(entry, found[name])
        return packed.getvalue()

    def tar(self) -> bytes:
        for name, source in self.config.packages.items():
            self.add(name, self.package(source))
        for name, content in safety_files(self.code).items():
            self.add(name, json.dumps(content).encode())
        self.add(VARIABLES, json.dumps(self.config.variables).encode())
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w", format=tarfile.GNU_FORMAT) as archive:
            for member, data in self.members:
                archive.addfile(member, io.BytesIO(data) if member.isfile() else None)
        return out.getvalue()


def download_providers(version: Version) -> None:
    """Get the providers that this version needs. Only here has Terraform internet, and here it runs no provider."""
    cache = ROOT / ".cache"
    cache.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as folder:
        work = Path(folder)
        code = shlex.quote(f"src/{version.folder}")
        script = (
            f"mkdir src out && tar -x -C src && cd {code} && terraform get -no-color >&2 && "
            "terraform providers mirror -platform=linux_amd64 /work/out"
        )
        done = subprocess.run(
            ["docker", "run", "--rm", "-i", "--user", f"{os.getuid()}:{os.getgid()}", "--cap-drop", "ALL",
             "--security-opt", "no-new-privileges:true", "-v", f"{work}:/work", "-w", "/work", "-e", "HOME=/work",
             "-e", "CHECKPOINT_DISABLE=1", "--entrypoint", "sh", image("hashicorp/terraform"), "-c", script],
            input=version.tar(), capture_output=True, timeout=900,
        )  # fmt: skip
        if done.returncode:
            raise CouldNotRehearse(f"the providers could not be downloaded: {'; '.join(errors(done))}")
        for packed in (work / "out").rglob("*.zip"):
            number, platform = packed.stem.split("_", 1)[1].split("_", 1)
            target = cache / "providers" / packed.parent.relative_to(work / "out") / number / platform
            if target.is_dir():
                continue
            unpacked = work / "unpacked" / packed.stem
            with zipfile.ZipFile(packed) as archive:
                archive.extractall(unpacked)  # noqa: S202 - zipfile never writes outside the folder
            for file in unpacked.iterdir():
                file.chmod(0o755)
            target.parent.mkdir(parents=True, exist_ok=True)
            unpacked.rename(target)


def safety_files(code: dict[str, bytes]) -> dict[str, Any]:
    """Override files: a local state instead of the real one, and our settings in every AWS provider block."""
    aliases: list[str | None] = []
    for name, data in code.items():
        if name.removesuffix(".json").endswith("_override.tf") or name.startswith("override.tf"):
            continue  # Overrides change existing provider blocks and don't add any.
        try:
            parsed = json.loads(data) if name.endswith(".json") else hcl2.loads(data.decode())
        except Exception as error:  # The parser has many error types.
            raise CouldNotRehearse(f"{name} can't be read: {type(error).__name__}") from error
        aliases += provider_aliases(parsed.get("provider", []))
    override: dict[str, Any] = {"terraform": {"backend": {"local": {"path": "/work/state/terraform.tfstate"}}}}
    if aliases:
        override["provider"] = {"aws": [SETTINGS | ({"alias": a} if a else {}) for a in aliases]}
    # Terraform reads override files in alphabetical order, and the last one wins.
    files: dict[str, Any] = {"zzzz_stuntman_override.tf.json": override}
    if None not in aliases:
        files["stuntman_provider.tf.json"] = {"provider": {"aws": SETTINGS}}
    return files


def provider_aliases(blocks: Any) -> list[str | None]:
    """The alias of each AWS provider block. None is the default one."""
    found: list[str | None] = []
    for block in blocks if isinstance(blocks, list) else [blocks]:
        for name, body in block.items():
            if name.strip('"') == "aws":
                for one in body if isinstance(body, list) else [body]:
                    alias = one.get("alias")
                    found.append(alias.strip('"') if alias else None)
    return found


class Terraform:
    def __init__(self, emulator: Emulator, config: Config, out: Path) -> None:
        self.emulator, self.out = emulator, out
        self.folder = shlex.quote(f"/work/src/{config.terraform}")
        self.provider = ""  # The version of the AWS provider, known after the first plan.
        self.timeout = config.timeout_minutes * 60

    def sh(self, script: str, data: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
        env = {"TF_DATA_DIR": "/work/data"}
        done = self.emulator.exec("terraform", "sh", "-c", script, env=env, data=data, timeout=self.timeout)
        self.emulator.check_alive()
        return done

    def load(self, version: Version) -> None:
        """Replace the code and keep the state, like a deploy does."""
        script = "rm -rf /work/src && mkdir -p /work/src /work/state && tar -x -C /work/src"
        if self.sh(script, version.tar()).returncode:
            raise CouldNotRehearse("could not copy the code into the container")

    def terraform(self, name: str, *args: str) -> subprocess.CompletedProcess[bytes]:
        done = self.sh(f"cd {self.folder} && terraform " + " ".join(args))
        with (self.out / f"{name}.txt").open("ab") as log:
            log.write(done.stdout + done.stderr)
        return done

    def plan(self, name: str) -> dict[str, Any]:
        """Initialise and plan. The plan is saved in the container under the same name."""
        started = self.terraform(name, "init -no-color -input=false")
        if started.returncode:
            raise CouldNotRehearse(f"terraform init failed: {'; '.join(errors(started))}")
        if found := re.search(rb"hashicorp/aws v(\d[\w.-]*\w)", started.stdout):
            self.provider = found[1].decode()
        backend = self.sh("cat /work/data/terraform.tfstate").stdout
        if json.loads(backend or b"{}").get("backend", {}).get("type") != "local":
            raise CouldNotRehearse("the state is not local, so nothing was applied")
        planned = self.terraform(
            name, f"plan -no-color -input=false -var-file={VARIABLES} -out=/work/{name}.tfplan")  # fmt: skip
        if planned.returncode:
            raise CouldNotRehearse(f"terraform plan failed: {'; '.join(errors(planned))}")
        return self.show(f"/work/{name}.tfplan")

    def apply(self, name: str, began: float = 0) -> tuple[list[str], list[ApplyStep]]:
        """Apply exactly the saved plan. Returns the errors, so an empty list is a success, and the timed steps."""
        done = self.sh(f"cd {self.folder} && terraform apply -json -input=false /work/{name}.tfplan")
        events = [json.loads(line) for line in done.stdout.splitlines() if line.startswith(b"{")]
        with (self.out / f"{name}.txt").open("ab") as log:
            log.write("".join(f"{e['@message']}\n" for e in events).encode() + done.stderr)
        found = [e["diagnostic"]["summary"] for e in events if e.get("diagnostic", {}).get("severity") == "error"]
        problems = [f"Error: {readable(text)}" for text in found] or errors(done)
        return problems if done.returncode else [], apply_steps(events, began)

    def show(self, plan: str = "") -> dict[str, Any]:
        done = self.sh(f"cd {self.folder} && terraform show -json {plan}")
        if done.returncode:
            raise CouldNotRehearse(f"terraform show failed: {'; '.join(errors(done))}")
        shown: dict[str, Any] = json.loads(done.stdout)
        return shown

    def state(self) -> dict[str, dict[str, Any]]:
        """Every resource that really exists, by address. Outputs can name things that were never created."""
        return dict(resources(self.show().get("values", {}).get("root_module", {})))


def errors(done: subprocess.CompletedProcess[bytes]) -> list[str]:
    lines = [line.strip(" │╷╵") for line in done.stderr.decode(errors="replace").splitlines()]
    return [line for line in lines if line.startswith("Error:")] or [f"exit code {done.returncode}"]


def readable(error: str) -> str:
    """The first line, without AWS's request IDs. The full text stays in the log."""
    return re.sub(r"(RequestID|HostID): [^,]*, ", "", error.splitlines()[0])


def apply_steps(events: list[dict[str, Any]], began: float) -> list[ApplyStep]:
    """When each resource was created, updated or deleted, from the output of `apply -json`."""
    open_since: dict[tuple[str, str], float] = {}
    found = []
    for event in events:
        if event["type"] not in ("apply_start", "apply_complete", "apply_errored"):
            continue
        at = round(datetime.fromisoformat(event["@timestamp"]).timestamp() - began, 1)
        address, action = event["hook"]["resource"]["addr"], event["hook"]["action"]
        if event["type"] == "apply_start":
            open_since[address, action] = at
        else:
            start = open_since.pop((address, action), at)
            ok = event["type"] == "apply_complete"
            found.append(ApplyStep(address=address, action=action, start=start, end=at, ok=ok))
    return found


def resources(module: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    found = [(r["address"], r) for r in module.get("resources", []) if r["mode"] == "managed"]
    for child in module.get("child_modules", []):
        found += resources(child)
    return found


def changes(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """What the plan does, without the values: they can be secret. Equal changes have an equal fingerprint."""
    found = []
    for r in plan.get("resource_changes", []):
        change = r["change"]
        if r["mode"] != "managed" or change["actions"] in (["no-op"], ["read"]):
            continue
        before, after = change["before"] or {}, change["after"] or {}
        known = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
        unknown = {k for k, v in (change.get("after_unknown") or {}).items() if v}
        # AWS fills in some attributes later, so they matter only if nothing else changed.
        attributes = sorted(known - unknown or unknown)
        content = json.dumps([r["address"], change["actions"], before, after, sorted(unknown)], sort_keys=True)
        found.append({
            "address": r["address"], "type": r["type"], "actions": change["actions"], "attributes": attributes,
            "fingerprint": hashlib.sha256(content.encode()).hexdigest(),
        })  # fmt: skip
    return found


def https_only(state: dict[str, dict[str, Any]], changed: list[str]) -> list[str]:
    """Changed resources with a rule about plain HTTP, like a policy that denies it. Read after the apply,
    because a plan often doesn't know the text of a new policy yet."""
    return [a for a in changed if a in state and "aws:securetransport" in json.dumps(state[a]["values"]).lower()]


def moves(plan: dict[str, Any]) -> dict[str, str]:
    """Old address to new address, from `moved` blocks."""
    found = plan.get("resource_changes", [])
    return {r["previous_address"]: r["address"] for r in found if "previous_address" in r}
