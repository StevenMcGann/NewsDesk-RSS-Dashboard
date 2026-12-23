"""Create the manifest for an offline release signature; never reads private keys."""
import argparse
import hashlib
import json
from pathlib import Path
import re

REPOSITORY = "StevenMcGann/NewsDesk-RSS-Dashboard"
MAX_ARCHIVE = 128 * 1024 * 1024


def create_manifest(archive, kind, security_floor):
    m = re.fullmatch(r"NewsDesk-(\d+\.\d+\.\d+)\.zip", archive.name)
    if not m or kind not in ("security", "regular"):
        raise ValueError("Choose a stable NewsDesk version ZIP and security or regular")
    if security_floor == "none":
        security_floor = None
    version_tuple = lambda value: tuple(map(int, value.split(".")))
    if (security_floor is not None and (not re.fullmatch(r"\d+\.\d+\.\d+", security_floor)
                                        or version_tuple(security_floor) > version_tuple(m[1]))
            or (kind == "security" and security_floor != m[1])):
        raise ValueError("Specify the minimum secure version; a security release sets it to this version")
    size = archive.stat().st_size
    if not 0 < size <= MAX_ARCHIVE:
        raise ValueError("The ZIP size is outside the updater limits")
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"format": 1, "repository": REPOSITORY, "version": m[1], "archive": archive.name,
            "sha256": digest, "size": size, "kind": kind, "security_floor": security_floor}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--kind", required=True, choices=("security", "regular"))
    parser.add_argument("--security-floor", required=True, help="Latest minimum secure version, or none if no security floor applies")
    args = parser.parse_args()
    manifest = create_manifest(args.archive, args.kind, args.security_floor)
    output = args.archive.with_name(args.archive.name + ".release.json")
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(manifest, stream, sort_keys=True, separators=(",", ":"))
    print(output)


if __name__ == "__main__":
    main()
