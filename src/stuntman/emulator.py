"""One clean emulator per rehearsal, and the promise that nothing stays behind."""

import json
import os
import re
import secrets
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path

from .errors import CouldNotRehearse

# shortcut: runs from a checkout of this repo, pack compose.yaml with the tool in Phase 3.
ROOT = Path(__file__).resolve().parents[2]
ACCOUNT = "000000000000"


def image(name: str = "floci/floci") -> str:
    """For example floci/floci:2.7.0@sha256:..."""
    lines = (ROOT / "compose.yaml").read_text().splitlines()
    return next(line.split()[1] for line in lines if f"image: {name}:" in line)


def docker(*args: str) -> list[str]:
    return subprocess.run(["docker", *args], text=True, capture_output=True, timeout=120).stdout.split()


def clean_up(run_id: str, quiet_checks: int = 1) -> int:
    """Remove everything that belongs to this rehearsal. Returns the number of things that are left."""
    # Our own containers first, or the emulator could start new ones meanwhile.
    labels = [f"label=com.docker.compose.project={run_id}", f"label=floci_namespace={run_id}"]
    left, quiet = [""], 0
    for _ in range(60):
        left = []
        for label in labels:
            for find, remove in (
                (["ps", "-aq"], ["rm", "-f", "-v"]),
                (["volume", "ls", "-q"], ["volume", "rm", "-f"]),
                (["network", "ls", "-q"], ["network", "rm"]),
            ):
                if found := docker(*find, "--filter", label):
                    left += found
                    docker(*remove, *found)
        quiet = 0 if left else quiet + 1
        if quiet == quiet_checks:
            break
        time.sleep(1)
    return len(left)


class Emulator:
    def __init__(self) -> None:
        self.id = f"stuntman-{secrets.token_hex(4)}"
        # Real AWS settings never reach Docker, and nobody's Compose settings change ours.
        kept = {k: v for k, v in os.environ.items() if not k.startswith(("AWS_", "TF_", "COMPOSE_"))}
        self.env = kept | {"STUNTMAN_ID": self.id}
        self.started: list[str] = []
        # Cleans up if this process is killed: its input ends when we are gone.
        self.guard = subprocess.Popen(
            [sys.executable, "-m", "stuntman.emulator", self.id],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
        )  # fmt: skip

    def command(self, *args: str) -> list[str]:
        return ["docker", "compose", "-f", str(ROOT / "compose.yaml"), "-p", self.id, "--profile", "tools", *args]

    def run(self, *args: str, data: bytes | None = None, timeout: float = 300) -> subprocess.CompletedProcess[bytes]:
        try:
            return subprocess.run(self.command(*args), env=self.env, input=data, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired as error:
            raise CouldNotRehearse(f"stopped after {timeout:.0f} seconds without an end") from error

    def exec(
        self, service: str, *command: str, env: Mapping[str, str] | None = None, data: bytes | None = None,
        timeout: float = 300,
    ) -> subprocess.CompletedProcess[bytes]:  # fmt: skip
        flags = [part for name, value in (env or {}).items() for part in ("-e", f"{name}={value}")]
        return self.run("exec", "-T", *flags, service, *command, data=data, timeout=timeout)

    def start(self) -> None:
        if not (ROOT / ".cache/providers").is_dir():
            raise CouldNotRehearse("the AWS provider is not downloaded yet. Run `stuntman prepare` first")
        done = self.run("up", "-d", "--wait", "--pull", "never")
        if done.returncode:
            raise CouldNotRehearse(f"the emulator did not start: {done.stderr.decode()[-500:]}")
        self.started = self.state()
        self.check_isolation()

    def state(self) -> list[str]:
        """Our three running containers: the emulator, Terraform and the probe."""
        label = f"label=com.docker.compose.project={self.id}"
        return sorted(docker("ps", "-q", "--no-trunc", "--filter", label, "--filter", "status=running"))

    def check_alive(self) -> None:
        """A dead emulator makes every apply fail. That says nothing about the change."""
        if len(self.started) != 3 or self.state() != self.started:
            raise CouldNotRehearse("the emulator or one of our own containers crashed")

    def check_isolation(self) -> None:
        """Fail closed: every container is on our one network, and that network has no way out."""
        ids = docker("ps", "-q", "--filter", f"label=com.docker.compose.project={self.id}")
        networks = docker("inspect", "-f", "{{range $name, $_ := .NetworkSettings.Networks}}{{$name}} {{end}}", *ids)
        shown = "".join(docker("network", "inspect", self.id))
        network = (json.loads(shown) or [{}])[0] if shown else {}
        closed = network.get("Internal") is True and network.get("Options", {}).get(
            "com.docker.network.bridge.gateway_mode_ipv4") == "isolated"  # fmt: skip
        if len(ids) != 3 or set(networks) != {self.id} or not closed:
            raise CouldNotRehearse("the private network is not closed, so nothing was applied")

    def logs(self) -> str:
        text = self.run("logs", "--no-color", "--tail", "400", "floci", timeout=60).stdout.decode(errors="replace")
        # The emulator makes up key IDs that secret scanners take for real ones.
        return re.sub(r"(AKIA|ASIA)[A-Z0-9]{12,}", "<emulator-key>", text)

    def stop(self) -> int:
        left = clean_up(self.id)
        self.guard.kill()
        self.guard.wait()
        return left


if __name__ == "__main__":
    sys.stdin.read()
    # A Docker command of the killed process may still be creating things, so look several times.
    clean_up(sys.argv[1], quiet_checks=8)
