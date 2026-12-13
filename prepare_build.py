"""Prepare a build-only copy from the Windows 0.2.5 amd64 cloud bundle."""

import argparse
import hashlib
import io
import tarfile
from pathlib import Path

from cloud import CHECKSUMS, PAYLOAD, verify

FILES = (
    "deploy/cloud/build-guest.sh",
    "deploy/cloud/Dockerfile.guest",
    "deploy/cloud/restore-apt-sources.sh",
    "internal/cage/apt-bootstrap.sh",
)


def adapt(script):
    # The generated service installer in the signed Windows kit uses these
    # runtime names. Require the installed service and agent, don't skip checks.
    changes = {
        "cage-audio.": "audio-output.",
        "journald@cage.": "journald@services.",
        "journald-dev-log@cage.": "journald-dev-log@services.",
        "/usr/local/lib/cage-browser-agent.mjs": "/usr/local/lib/browser-agent.mjs",
        "/home/cage/.cache/cage/downloads": "/home/cage/.cache/tool-downloads",
        "test ! -e /etc/claude-cage/browser-control.json": "test ! -e /etc/workbench/browser-control.json; test ! -e /etc/claude-cage/browser-control.json",
        "test ! -e /home/cage/.config/claude-cage/browser-password": "test ! -e /home/cage/.config/workbench/browser-password; "
        "test ! -e /home/cage-browser/.vnc/passwd; "
        "test ! -e /home/cage/.config/claude-cage/browser-password",
        "test ! -e /home/cage/.config/code-server/config.yaml": "test ! -e /home/cage/.config/workbench/code-server.yaml; "
        "test ! -e /home/cage/.config/code-server/config.yaml",
        "test ! -e /etc/systemd/system/cage-memory.service": "test ! -e /etc/systemd/system/memory-reserve.service; "
        "test ! -e /etc/systemd/system/cage-memory.service",
    }
    for before, after in changes.items():
        if before not in script:
            raise ValueError(f"Unknown builder, missing {before}")
        script = script.replace(before, after)
    return script


def prepare(bundle, destination):
    if verify(bundle) != CHECKSUMS[PAYLOAD]:
        raise ValueError("Expected the upstream online kit")
    destination.mkdir(exist_ok=False)
    target = destination / PAYLOAD
    with tarfile.open(bundle / PAYLOAD) as tar, tarfile.open(target, "x:") as output:
        for entry in tar:
            stream = tar.extractfile(entry) if entry.isfile() else None
            name = entry.name.removeprefix("./")
            if name in FILES:
                data = stream.read()
                if name.endswith("build-guest.sh"):
                    data = adapt(data.decode()).encode()
                path = destination / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(data)
                stream = io.BytesIO(data)
                entry.size = len(data)
            output.addfile(entry, stream)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    (destination / (PAYLOAD + ".sha256")).write_text(digest + "\n", encoding="ascii")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("bundle", type=Path)
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    prepare(args.bundle, args.destination)
