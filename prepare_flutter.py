"""Generate Flutter hosts once, or sync app sources into existing generated hosts."""

from pathlib import Path
import argparse
import plistlib
import shutil
import subprocess
import xml.etree.ElementTree as ET

parser = argparse.ArgumentParser()
parser.add_argument(
    "--sync", action="store_true", help="Refresh client source files from frontend/"
)
parser.add_argument("--offline", action="store_true", help="Use cached dependencies")
args = parser.parse_args()
root = Path(__file__).resolve().parent
dest = root / "client"
tool = shutil.which("flutter")
if not tool:
    raise SystemExit("Install Flutter and add it to PATH first.")
if args.sync:
    if not (dest / "pubspec.yaml").is_file():
        raise SystemExit("Generate the client once before syncing.")
else:
    if dest.exists():
        raise SystemExit("client exists. Use --sync to refresh the generated source.")
    subprocess.run(
        [
            tool,
            "--no-version-check",
            "create",
            "--empty",
            "--no-pub",
            "--platforms=android,ios,windows,macos,web",
            "--project-name",
            "chess_studio",
            str(dest),
        ],
        check=True,
    )
    uri = "http://schemas.android.com/apk/res/android"
    ET.register_namespace("android", uri)
    key = "{" + uri + "}"
    manifest = dest / "android/app/src/main/AndroidManifest.xml"
    doc = ET.parse(manifest)
    if not any(
        n.get(key + "name") == "android.permission.INTERNET"
        for n in doc.findall("uses-permission")
    ):
        ET.SubElement(
            doc.getroot(),
            "uses-permission",
            {key + "name": "android.permission.INTERNET"},
        )
    doc.find("application").set(key + "label", "Sigma Chess")
    doc.write(manifest, encoding="utf-8", xml_declaration=True)
    index = dest / "web/index.html"
    index.write_text(
        index.read_text().replace(
            "<title>chess_studio</title>", "<title>Sigma Chess</title>"
        )
    )

for path in (dest / "macos/Runner").glob("*.entitlements"):
    data = plistlib.loads(path.read_bytes())
    data["com.apple.security.network.client"] = True
    if not data.get("com.apple.security.files.user-selected.read-write"):
        data["com.apple.security.files.user-selected.read-only"] = True
    path.write_bytes(plistlib.dumps(data))

shutil.copytree(
    root / "frontend",
    dest,
    dirs_exist_ok=True,
    ignore=shutil.ignore_patterns(".dart_tool", "build", ".flutter-plugins*"),
)
subprocess.run(
    [tool, "--no-version-check", "pub", "get"]
    + (["--offline"] if args.offline else []),
    cwd=dest,
    check=True,
)
print("Open client/ to run Flutter.")
