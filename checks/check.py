#!/usr/bin/env python3
"""Checks one version of the app before it may be published.

    check.py <folder> --tag v1.0 --repository owner/name --previous <versionCode> --report report.md

The folder holds the files that go with the version: the app itself (.apk), update.json and libraries.txt.
What the app is supposed to be is written down in expected.json, next to this file.
The exit status is 0 only when every check passed. A check that can't be carried out counts as failed.

Only Python's own library is used. From Android's build tools it needs apksigner, aapt2 and apkanalyzer, and from
ClamAV it needs clamscan, or Docker to run it with.
"""
import argparse
import datetime
import glob
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ElementTree
import zipfile

ANDROID = "{http://schemas.android.com/apk/res/android}"
OSV = "https://api.osv.dev/v1"
GOOGLE = "https://dl.google.com/dl/android/maven2"
MAVEN_CENTRAL = "https://repo1.maven.org/maven2"


class Failed(Exception):
    """The version doesn't pass, and this says why."""


def require(condition, why):
    if not condition:
        raise Failed(why)


def run(*command, **options):
    done = subprocess.run(command, capture_output=True, text=True, **options)
    require(done.returncode == 0, f"{os.path.basename(command[0])} stopped: {(done.stderr or done.stdout).strip()[-400:]}")
    return done.stdout


def tool(name):
    """Finds one of Android's build tools, the newest where there are several."""
    home = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or ""
    places = glob.glob(f"{home}/build-tools/*/{name}") + glob.glob(f"{home}/cmdline-tools/*/bin/{name}")

    def version(path):
        return [int(part) for part in re.findall(r"\d+", path.removeprefix(home))]

    found = max(places, key=version, default=None) or shutil.which(name)
    require(found, f"{name} isn't installed here")
    return found


def fetch(address, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(address, data, {"Content-Type": "application/json"} if data else {})
    for pause in (15, 30, 60, 0):
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                return answer.read()
        except urllib.error.HTTPError as problem:
            # The places with the originals ask for some patience now and then. Anything else is a reason to stop.
            if not pause or problem.code not in (429, 502, 503, 504):
                raise
            time.sleep(pause)


class Version:
    """The files of one version, and what they should be."""

    def __init__(self, folder, tag, repository, previous, expected):
        self.folder, self.tag, self.repository, self.previous, self.expected = folder, tag, repository, previous, expected
        apps = [name for name in os.listdir(folder) if name.endswith(".apk")]
        require(len(apps) == 1, f"There should be one app, and there are {len(apps)}")
        self.name = apps[0]
        self.apk = os.path.join(folder, self.name)
        extra = set(os.listdir(folder)) - {self.name, "update.json", "libraries.txt"}
        require(not extra, f"Files that don't belong to a version: {', '.join(sorted(extra))}")
        with open(os.path.join(folder, "update.json"), encoding="utf-8") as file:
            self.update = json.load(file)
        with open(os.path.join(folder, "libraries.txt"), encoding="utf-8") as file:
            self.libraries = [line.strip() for line in file if line.strip()]
        self.manifest = ElementTree.fromstring(run(tool("apkanalyzer"), "manifest", "print", self.apk))


def signature(version):
    """Signed with the app's own key"""
    shown = run(tool("apksigner"), "verify", "--verbose", "--print-certs", "--min-sdk-version", "31", version.apk)
    keys = re.findall(r"certificate SHA-256 digest: ([0-9a-f]{64})", shown)
    require(keys == [version.expected["certificate"]], f"It is signed with {', '.join(keys) or 'nothing'}")
    require(re.search(r"\(APK Signature Scheme v[23]\): true", shown), "The signature doesn't cover the whole file")
    return f"Certificate {keys[0]}"


def listing(version):
    """update.json describes exactly this file"""
    with open(version.apk, "rb") as file:
        digest = hashlib.sha256(file.read()).hexdigest()
    root, update = version.manifest, version.update
    require(update["sha256"] == digest, "The checksum belongs to another file")
    require(update["apkUrl"] == f"https://github.com/{version.repository}/releases/download/{version.tag}/{version.name}",
            f"The address points somewhere else: {update['apkUrl']}")
    require(str(update["versionCode"]) == root.get(ANDROID + "versionCode"), "The version number doesn't match the app")
    require(update["versionName"] == root.get(ANDROID + "versionName"), "The version name doesn't match the app")
    require(version.tag == "v" + update["versionName"], f"The tag {version.tag} doesn't match version {update['versionName']}")
    require(update["versionCode"] > version.previous, f"Version {update['versionCode']} isn't newer than {version.previous}")
    require(str(update["minSdk"]) == root.find("uses-sdk").get(ANDROID + "minSdkVersion"), "The Android version doesn't match the app")
    return f"SHA-256 {digest}"


def permissions(version):
    """Asks for the expected permissions and nothing else"""
    root = version.manifest
    require(root.get("package") == version.expected["package"], f"This is another app: {root.get('package')}")
    asked = {node.get(ANDROID + "name") for tag in ("uses-permission", "uses-permission-sdk-23") for node in root.iter(tag)}
    allowed = set(version.expected["permissions"])
    require(asked <= allowed, f"New permissions: {', '.join(sorted(asked - allowed))}")
    return ", ".join(sorted(name.rsplit(".", 1)[-1] for name in asked if name.startswith("android.")))


def openings(version):
    """Closed to other apps, apart from the expected ways in"""
    application = version.manifest.find("application")
    for flag in ("debuggable", "testOnly", "usesCleartextTraffic", "sharedUserId"):
        require(application.get(ANDROID + flag) != "true", f"{flag} is on")
    require(version.manifest.get(ANDROID + "sharedUserId") is None, "It shares its data with other apps")
    ways_in = {
        node.get(ANDROID + "name")
        for kind in ("activity", "activity-alias", "service", "receiver", "provider") for node in application.iter(kind)
        if node.get(ANDROID + "exported") == "true" or (node.get(ANDROID + "exported") is None and node.find("intent-filter") is not None)
    }
    allowed = set(version.expected["exported"])
    require(ways_in <= allowed, f"New ways in: {', '.join(sorted(ways_in - allowed))}")
    return ", ".join(sorted(name.rsplit(".", 1)[-1] for name in ways_in))


def addresses(version):
    """Knows no other places on the internet than the expected ones"""
    known, places, code = version.expected["addresses"], {}, b""
    with zipfile.ZipFile(version.apk) as app:
        for name in app.namelist():
            if re.fullmatch(r"classes\d*\.dex|.*\.xml|resources\.arsc", name):
                data = app.read(name)
                code += data if name.endswith(".dex") else b""
                for text in (data, data.replace(b"\0", b"")):
                    for place in re.findall(rb"(?i)https?://([a-z0-9-]+(?:\.[a-z0-9-]+)+)", text):
                        places[place.decode().lower()] = name
    new = [f"{place} in {name}" for place, name in sorted(places.items()) if place not in known]
    require(not new, f"New addresses: {', '.join(new)}")
    updates = f"https://github.com/{version.repository}/releases/latest/download/update.json"
    require(updates.encode() in code, "It doesn't look for new versions on this page")
    return f"{len(places)}, and it looks for new versions at {updates}"


def published(library, release):
    """A library just as its makers publish it."""
    group, artifact = library.split(":")
    shelf = GOOGLE if group.startswith(("androidx.", "com.google.")) else MAVEN_CENTRAL
    return fetch(f"{shelf}/{group.replace('.', '/')}/{artifact}/{release}/{artifact}-{release}.aar")


def native(version):
    """Holds no program parts of unknown origin"""
    originals = {}
    with zipfile.ZipFile(version.apk) as app:
        names = app.namelist()
        code = {name for name in names if re.fullmatch(r"classes\d*\.dex", name)}
        inside = {name for name in names if name not in code and re.search(r"\.(so|dex|jar|apk|aar|sh|elf|exe|bin)$", name, re.I)}
        for name in set(names) - code - inside:
            with app.open(name) as file:
                start = file.read(8)
            if start.startswith((b"\x7fELF", b"dex\n", b"MZ", b"#!")):
                inside.add(name)
        known = version.expected["native"]
        extra = inside - set(known)
        require(not extra, f"Unexpected program parts: {', '.join(sorted(extra))}")
        for name, library in known.items():
            require(name in inside, f"{name} is missing")
            release = [line.split(":")[2] for line in version.libraries if line.startswith(library + ":")]
            require(len(release) == 1, f"libraries.txt doesn't say which {library} this is")
            if library not in originals:
                originals[library] = published(library, release[0])
            with zipfile.ZipFile(io.BytesIO(originals[library])) as official:
                original = official.read(name.replace("lib/", "jni/", 1))
            require(original == app.read(name), f"{name} differs from the published copy in {library}:{release[0]}")
    return f"{len(known)} parts, each the same as the copy that its makers publish"


def vulnerabilities(version):
    """No library with a known security problem"""
    listed = dict(line.rsplit(":", 1) for line in version.libraries)
    with zipfile.ZipFile(version.apk) as app:
        for name in app.namelist():
            mark = re.fullmatch(r"META-INF/((?:androidx|com\.google)[^/]*)_([^/_]+)\.version", name)
            if mark:
                library, inside = ":".join(mark.groups()), app.read(name).decode().strip()
                if inside[:1].isdigit():
                    require(listed.get(library) == inside, f"The app holds {library} {inside}, and libraries.txt says {listed.get(library)}")
    queries = [{"package": {"ecosystem": "Maven", "name": library}, "version": release} for library, release in listed.items()]
    answers = json.loads(fetch(OSV + "/querybatch", {"queries": queries}))["results"]
    require(len(answers) == len(queries), "The list of known problems gave an incomplete answer")
    problems = [
        f"{query['package']['name']} {query['version']}: {problem['id']}"
        for query, answer in zip(queries, answers) for problem in answer.get("vulns", [])
    ]
    require(not problems, "; ".join(problems))
    return f"{len(queries)} libraries looked up at osv.dev"


def malware(version):
    """No virus or other malware found"""
    folder = os.path.abspath(version.folder)
    if shutil.which("clamscan"):
        scan = ["clamscan"]
    else:
        require(shutil.which("docker"), "ClamAV isn't installed here")
        # The list that comes with it can be weeks old, so the newest one is fetched first. The scan itself runs without a network.
        lists = ["-v", "malware-lists:/var/lib/clamav"]
        run("docker", "run", "--rm", *lists, "clamav/clamav:stable", "freshclam")
        scan = ["docker", "run", "--rm", "--network", "none", *lists, "-v", f"{folder}:{folder}:ro", "clamav/clamav:stable", "clamscan"]
    about = run(*scan, "--version").strip()
    dated = re.search(r"/(\d+)/\w{3} (\w{3})\s+(\d+) [\d:]+ (\d{4})", about)
    require(dated, f"ClamAV has no list of known malware: {about}")
    made = datetime.datetime.strptime(" ".join(dated.groups()[1:]), "%b %d %Y")
    age = (datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - made).days
    require(age <= 7, f"ClamAV's list of known malware is {age} days old")
    # Without a limit on time, and with an alarm when something is too big, nothing is left out without a word.
    shown = run(*scan, "--recursive", "--alert-broken-media=no", "--max-filesize=1000M", "--max-scansize=2000M", "--max-scantime=0", "--alert-exceeds-max=yes", folder)
    known = re.search(r"Known viruses: (\d+)", shown)
    require(known and int(known[1]) > 1_000_000, "ClamAV's list of known malware looks incomplete")
    require("Infected files: 0" in shown, f"ClamAV found something: {shown[:400]}")
    return f"ClamAV, {int(known[1]):,} known samples, list of {made:%Y-%m-%d}"


# Things that could tell something about whoever made the app, or let someone else use their accounts.
GIVEAWAYS = {
    "a folder on a computer": rb"(?:/home/|/root/|/Users/|[A-Z]:\\Users\\)[\w.-]+",
    "a private key": rb"-----BEGIN [A-Z ]*PRIVATE KEY",
    "a GitHub key": rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_\w{30,})",
    "a Google key": rb"\bAIza[\w-]{35}",
    "an Amazon key": rb"\bAKIA[0-9A-Z]{16}\b",
    "another service's key": rb"\b(?:sk-[A-Za-z0-9_-]{24,}|xox[abprs]-[\w-]{10,}|hf_[A-Za-z0-9]{30,})",
    "a link to a conversation": rb"claude\.ai/|chatgpt\.com/|\bsession_[0-9A-Za-z]{12,}",
}
EMAIL = rb"\b[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.(?:com|net|org|edu|io|dev|me|us|uk|de|co|info|gov|mail)\b"


def giveaways(version):
    """No personal details, keys or file locations"""
    # The licences of the libraries name their authors. These are kept as checksums, so as not to spread the addresses.
    authors = version.expected["authors"]
    found = set()

    def look(name, data):
        for text in (data, data.replace(b"\0", b"")):
            for what, pattern in GIVEAWAYS.items():
                if re.search(pattern, text):
                    found.add(f"{what} in {name}")
            for hit in re.findall(EMAIL, text):
                mark = hashlib.sha256(hit.lower()).hexdigest()[:16]
                if mark not in authors:
                    found.add(f"an email address in {name} ({mark})")

    for name in sorted(os.listdir(version.folder)):
        if name != version.name:
            with open(os.path.join(version.folder, name), "rb") as file:
                look(name, file.read())
    with zipfile.ZipFile(version.apk) as app, open(version.apk, "rb") as file:
        for name in app.namelist():
            if name not in version.expected["native"]:  # those are the same as the published ones, see native()
                look(name, app.read(name))
        file.seek(max(entry.header_offset + entry.compress_size for entry in app.infolist()))
        look("the signature", file.read())
    require(not found, "; ".join(sorted(found)))
    return "The app, its texts and the files next to it"


CHECKS = [signature, listing, permissions, openings, addresses, native, vulnerabilities, malware, giveaways]


def main():
    parser = argparse.ArgumentParser(description="Checks one version of the app before it may be published.")
    parser.add_argument("folder")
    parser.add_argument("--tag", required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--previous", type=int, required=True, help="versionCode of the newest published version, or 0")
    parser.add_argument("--report", required=True)
    parser.add_argument("--only", nargs="*", help="names of checks, to try out a few")
    given = parser.parse_args()
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "expected.json"), encoding="utf-8") as file:
        expected = json.load(file)

    passed, rows = True, []
    try:
        version = Version(given.folder, given.tag, given.repository, given.previous, expected)
    except (Failed, OSError, ValueError, KeyError) as problem:
        sys.exit(f"This version can't be read: {problem}")
    for check in CHECKS:
        if given.only and check.__name__ not in given.only:
            continue
        try:
            mark, note = "Passed", check(version)
        except Failed as problem:
            mark, note, passed = "Failed", str(problem), False
        except Exception as problem:  # whatever went wrong, the check wasn't carried out
            mark, note, passed = "Failed", f"Couldn't be carried out: {problem!r}", False
        print(f"{mark}: {check.__doc__}. {note}", flush=True)
        rows.append(f"| {check.__doc__} | {mark} | {note.replace('|', '/')} |")

    now = datetime.datetime.now(datetime.timezone.utc)
    with open(given.report, "w", encoding="utf-8") as file:
        file.write(f"## Security checks for {given.tag}\n\nCarried out on {now:%Y-%m-%d at %H:%M} UTC, on the exact files below.\n\n")
        file.write("| Check | Result | Details |\n| --- | --- | --- |\n" + "\n".join(rows) + "\n")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
