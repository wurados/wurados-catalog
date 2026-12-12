import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit


HEX = re.compile(r"[0-9a-f]{64}")
REPO = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+")
PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+")
APP_ID = re.compile(r"[a-z0-9-]+")
MAX_BYTES = 2 * 1024 * 1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_release(release, repository):
    url = urlsplit(release["apkUrl"])
    expected = f"/{repository}/releases/download/"
    require(url.scheme == "https" and url.netloc == "github.com" and url.path.startswith(expected)
            and url.path.endswith(".apk") and not url.query and not url.fragment
            and not any(part in (".", "..") for part in url.path.split("/")), "Invalid APK URL")
    require(type(release["versionCode"]) is int and 1 <= release["versionCode"] <= 2100000000, "Invalid versionCode")
    require(type(release["size"]) is int and 1 <= release["size"] <= 1024**3, "Invalid APK size")
    require(HEX.fullmatch(release["sha256"]), "Invalid APK digest")
    require(release["channel"] in {"stable", "experimental"}, "Invalid release channel")
    require(isinstance(release["version"], str) and release["version"], "Missing version")
    require(isinstance(release["changes"], str), "Invalid changes")
    date = release["publishedAt"]
    require(date.endswith("Z"), "Publication timestamp must be UTC")
    datetime.fromisoformat(date.replace("Z", "+00:00"))


def validate(data):
    require(data["schema"] == 1 and isinstance(data["apps"], list), "Invalid catalog schema")
    ids, packages = set(), set()
    for entry in data["apps"]:
        app_id, package = entry["id"], entry["packageName"]
        require(APP_ID.fullmatch(app_id) and app_id not in ids, "Invalid or duplicate app ID")
        require(PACKAGE.fullmatch(package) and package not in packages, "Invalid or duplicate package")
        require(REPO.fullmatch(entry["repository"]), "Invalid repository")
        require(HEX.fullmatch(entry["certificateSha256"]), "Invalid signing certificate digest")
        for field in ("name", "description"):
            require(isinstance(entry[field], str) and entry[field].strip(), f"Missing {field}")
        icon = urlsplit(entry["icon"])
        require(not entry["icon"] or (icon.scheme == "https" and icon.netloc == "raw.githubusercontent.com"),
                "Icon should be hosted at raw.githubusercontent.com")
        require(isinstance(entry["releases"], list) and entry["releases"], "Missing releases")
        codes = set()
        for release in entry["releases"]:
            validate_release(release, entry["repository"])
            require(release["versionCode"] not in codes, "Duplicate versionCode")
            codes.add(release["versionCode"])
        ids.add(app_id)
        packages.add(package)
    require(len(serialize(data).encode("utf-8")) <= MAX_BYTES, "Catalog is too large")


def serialize(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def add(data, args):
    metadata = json.loads(args.metadata.read_text(encoding="utf-8-sig"))
    release = metadata["release"]
    validate_release(release, metadata["repository"])
    require(args.apk.stat().st_size == release["size"], "APK size differs from release metadata")
    checksum = hashlib.sha256()
    with args.apk.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
    require(checksum.hexdigest() == release["sha256"], "APK digest differs from release metadata")
    entry = next((app for app in data["apps"] if app["id"] == args.id), None)
    if entry is None:
        require(args.name and args.description, "New apps require --name and --description")
        entry = {
            "id": args.id, "name": args.name, "description": args.description, "icon": args.icon or "",
            **{field: metadata[field] for field in ("packageName", "repository", "certificateSha256")},
            "releases": [],
        }
        data["apps"].append(entry)
    for field in ("packageName", "repository", "certificateSha256"):
        require(entry[field] == metadata[field], f"{field} changed for {args.id}")
    previous = next((item for item in entry["releases"] if item["versionCode"] == release["versionCode"]), None)
    if previous is not None:
        require(previous == release, "Cannot overwrite already published versionCode")
    else:
        require(not entry["releases"] or release["versionCode"] > max(item["versionCode"] for item in entry["releases"]),
                "New releases require a globally increasing versionCode")
        entry["releases"].insert(0, release)
    for field in ("name", "description", "icon"):
        if getattr(args, field) is not None:
            entry[field] = getattr(args, field)
    validate(data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", type=Path, default=Path("catalog.json"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate")
    update = commands.add_parser("add")
    update.add_argument("--id", required=True)
    update.add_argument("--metadata", type=Path, required=True)
    update.add_argument("--apk", type=Path, required=True)
    update.add_argument("--name")
    update.add_argument("--description")
    update.add_argument("--icon")
    args = parser.parse_args()
    try:
        require(args.catalog.stat().st_size <= MAX_BYTES, "Catalog is too large")
        data = json.loads(args.catalog.read_text(encoding="utf-8"))
        validate(data)
        if args.command == "add":
            add(data, args)
            temporary = args.catalog.with_suffix(".tmp")
            temporary.write_text(serialize(data), encoding="utf-8")
            temporary.replace(args.catalog)
    except (OSError, KeyError, TypeError, ValueError, AttributeError) as failure:
        parser.exit(1, f"Catalog error: {failure}\n")
    print(f"OK: {len(data['apps'])} app(s)")


if __name__ == "__main__":
    main()
