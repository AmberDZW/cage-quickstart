"""Assemble a server kit from verified build inputs without local account metadata."""

import argparse
import hashlib
import shutil
import tarfile
import tempfile
from pathlib import Path

from cloud import BASE, PAYLOAD, VERSION, verify
from prepare_build import prepare


def normalize_offline(stage):
    """Keep all eight payloads byte-identical and discard host-specific tar headers."""
    expected = {
        "image-id", "guest.tar.zst", "cage", "mihomo",
        "cage-container-engine.service", "cage-server.service",
        "docker-29.9.1.tgz", "docker-rootless-extras-29.9.1.tgz",
    }
    verify(stage)
    clean = stage / "normalized.tar"
    with tarfile.open(stage / PAYLOAD) as src, tarfile.open(clean, "x:") as dst:
        for item in src:
            if not item.isfile() or item.name not in expected:
                raise ValueError("Unexpected offline bundle member")
            expected.remove(item.name)
            info = tarfile.TarInfo(item.name)
            info.size = item.size
            info.mode = item.mode & 0o777
            with src.extractfile(item) as fp:
                dst.addfile(info, fp)
    if expected:
        raise ValueError("Incomplete offline bundle")
    digest = hashlib.sha256()
    with clean.open("rb") as fp:
        for chunk in iter(lambda: fp.read(2**20), b""):
            digest.update(chunk)
    clean.replace(stage / PAYLOAD)
    (stage / (PAYLOAD + ".sha256")).write_bytes((digest.hexdigest() + "\n").encode())


def build(output, assets, upstream, offline=None):
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        stage = Path(work)
        for name in ("agent.py", "cloud.py", "quickstart.py", "start.sh", "README.md"):
            shutil.copyfile(BASE / name, stage / name)
        shutil.copyfile(upstream / "deploy/cloud/lifecycle.sh", stage / "lifecycle.sh")
        shutil.copytree(assets / "licenses", stage / "licenses")
        source = upstream / "_output/linux-deps/mihomo-v1.19.33-source.tar.gz"
        if hashlib.sha256(source.read_bytes()).hexdigest() != (
            "e7c596b37ff27ec487d19b1920f73e0c97a78067ea35766530ee9659ade72711"
        ):
            raise ValueError("Mihomo source checksum mismatch")
        shutil.copyfile(source, stage / "licenses" / source.name)
        if not offline:
            with tempfile.TemporaryDirectory(dir=output.parent) as build:
                clean = Path(build)
                shutil.copyfile(stage / "lifecycle.sh", clean / "lifecycle.sh")
                shutil.copyfile(assets / PAYLOAD, clean / PAYLOAD)
                prepare(clean, clean / "adapted")
                for name in (PAYLOAD, PAYLOAD + ".sha256"):
                    shutil.copyfile(clean / "adapted" / name, stage / name)
        else:
            for name in (PAYLOAD, PAYLOAD + ".sha256"):
                shutil.copyfile(offline / name, stage / name)
            normalize_offline(stage)
        digest = verify(stage)
        with tarfile.open(stage / PAYLOAD) as tar:
            names = {item.name.removeprefix("./") for item in tar}
            expected = (
                {"image-id", "guest.tar.zst", "cage", "mihomo"}
                if offline
                else {"engine-downloads", "cage.gz", "mihomo.gz"}
            )
            if not expected <= names:
                raise ValueError("Unexpected payload format")
        with tarfile.open(output, "x:") as tar:
            for file in sorted(stage.rglob("*")):
                if not file.is_file() or file.is_symlink():
                    continue
                info = tar.gettarinfo(
                    str(file), "cage-quickstart/" + file.relative_to(stage).as_posix()
                )
                info.uid = info.gid = info.mtime = 0
                info.uname = info.gname = ""
                info.mode = 0o755 if file.name == "start.sh" else 0o644
                with file.open("rb") as src:
                    tar.addfile(info, src)
        print(f"Cage {VERSION} payload sha256 {digest}")
    h = hashlib.sha256()
    with output.open("rb") as src:
        for block in iter(lambda: src.read(2**20), b""):
            h.update(block)
    output.with_suffix(".tar.sha256").write_bytes(
        f"{h.hexdigest()}  {output.name}\n".encode("ascii")
    )
    print(h.hexdigest(), output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--upstream", type=Path, required=True)
    parser.add_argument("--offline", type=Path)
    a = parser.parse_args()
    build(a.output, a.assets, a.upstream, a.offline)
