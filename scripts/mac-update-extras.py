#!/usr/bin/env python3
"""Cobertura complementar do Mac. Sem --apply, apenas consulta."""
import argparse
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HOME = Path.home()
STATE = HOME / ".local/state/mac-daily-update"
TOOLS = HOME / ".t3/tools/antigravity-acp/darwin-arm64"


def run(*args, timeout=40):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True, timeout=timeout).stdout.strip()


def fetch(url):
    return run("curl", "-fsSL", "--max-time", "25", "--proto", "=https", url)


def numbers(version):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,4}", version):
        raise ValueError("versão desconhecida")
    return tuple(map(int, version.split(".")))


def report(name, current, latest):
    if numbers(current) < numbers(latest):
        print(f"pending {name} {current} → {latest}")


def tailscale():
    if shutil.which("tailscale"):
        server = json.loads(run("tailscale", "status", "--json"))["Version"].split("-")[0]
        cli = run("tailscale", "version").splitlines()[0]
        report("Tailscale serviço", server, cli)
        report("Tailscale CLI", cli, server)


def t3():
    if not shutil.which("t3"):
        return
    pattern = r"v[0-9.]+-nightly\.(\d{8}\.\d+)"
    current = re.search(pattern, run("t3", "--version"))
    if current:
        releases = json.loads(fetch("https://api.github.com/repos/pingdotgg/t3code/releases?per_page=30"))
        versions = [m[1] for r in releases if not r["draft"]
                    and (m := re.fullmatch(pattern, r["tag_name"]))]
        report("T3 nightly", current[1], max(versions, key=numbers))


def antigravity():
    active = TOOLS / "active.json"
    if active.exists():
        release = json.loads(active.read_text())["releaseId"]
        binary = TOOLS / "versions" / release / "antigravity"
        url = "https://antigravity-cli-auto-updater-974169037036.us-central1.run.app/manifests/darwin_arm64.json"
        report("Antigravity do T3", run(binary, "--version"), json.loads(fetch(url))["version"])


def install_app(app, current, latest):
    # Nunca substituir um app aberto nem confiar só no número informado no feed.
    dest = Path("/Applications") / (app + ".app")
    if dest.is_symlink() or not os.access(dest.parent, os.W_OK):
        return False
    if str(dest) in run("ps", "-axo", "comm="):
        return False
    if app == "LinearMouse":
        team, identifier = "C5686NKYJ7", "com.lujjjh.LinearMouse"
        url = f"https://dl.linearmouse.org/v{latest}/LinearMouse.dmg"
    else:
        team, identifier = "SG757CDLMJ", "com.8BitDo.UltimateV2"
        url = ("https://support.8bitdo.com/bd-uploads/files/ultimate_soft/"
               f"8BitDo_Ultimate_Software_V2_macOS_V{latest}.zip")
    req = f'=anchor apple generic and identifier "{identifier}" and certificate leaf[subject.OU] = "{team}"'

    def verify(path, expected):
        run("codesign", "--verify", "--deep", "--strict", "-R", req, str(path))
        info = plistlib.loads((path / "Contents/Info.plist").read_bytes())
        if info["CFBundleShortVersionString"] != expected:
            raise ValueError("versão inesperada")

    verify(dest, current)
    with tempfile.TemporaryDirectory(dir=STATE) as tmp:
        base = Path(tmp)
        archive = base / url.rsplit("/", 1)[1]
        run("curl", "-fsSL", "--proto", "=https", "--max-time", "150",
            "--max-filesize", "300000000", "-o", str(archive), url, timeout=160)
        source = base / "source"
        stage = base / dest.name
        source.mkdir()
        disk = archive.suffix == ".dmg"
        if disk:
            run("hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", str(source), str(archive))
        try:
            if not disk:
                run("ditto", "-x", "-k", str(archive), str(source))
            package, = source.glob("*.app")
            if package.is_symlink():
                raise ValueError("app inválido")
            run("ditto", str(package), str(stage))
        finally:
            if disk:
                run("hdiutil", "detach", str(source))
        verify(stage, latest)
        run("spctl", "--assess", "--type", "execute", str(stage))
        if str(dest) in run("ps", "-axo", "comm="):
            return False
        verify(dest, current)
        backup = Path(tempfile.mkdtemp(dir=STATE, prefix="app-backup-")) / dest.name
        dest.rename(backup)
        try:
            stage.rename(dest)
        except OSError:
            backup.rename(dest)
            raise
        print(f"changed {app} {current} → {latest}")
        return True


def appcast(app, url, apply):
    info = Path("/Applications") / (app + ".app/Contents/Info.plist")
    if not info.exists():
        return
    current = plistlib.loads(info.read_bytes())["CFBundleShortVersionString"]
    titles = [x.text.strip().lstrip("v") for x in ET.fromstring(fetch(url)).findall(".//item/title")
              if x.text and re.fullmatch(r"v?\d+(?:\.\d+)+", x.text.strip())]
    latest = max(titles, key=numbers)
    if (apply and numbers(current) < numbers(latest)
            and numbers(current)[0] == numbers(latest)[0]
            and install_app(app, current, latest)):
        return
    report(app, current, latest)


def pm2():
    package = HOME / ".bun/install/global/node_modules/pm2/package.json"
    if not package.exists():
        return
    latest = run("npm", "view", "pm2", "version")
    current = json.loads(package.read_text())["version"]
    report("PM2 Bun", current, latest)
    pid = HOME / ".pm2/pm2.pid"
    if pid.exists():
        daemon = run("ps", "-p", str(int(pid.read_text())), "-o", "comm=")
        match = re.search(r"PM2 v([\d.]+)", daemon)
        if not match:
            raise ValueError("daemon")
        report("PM2 ativo", match[1], current)


def runner():
    path = HOME / "actions-runner/bin"
    if path.is_symlink():
        url = "https://api.github.com/repos/actions/runner/releases/latest"
        report("Actions Runner", path.resolve().name.split(".", 1)[1],
               json.loads(fetch(url))["tag_name"].lstrip("v"))


def python_versions():
    if shutil.which("uv"):
        versions = {}
        for line in run("uv", "python", "list", "--offline", "--no-cache").splitlines():
            match = re.match(r"cpython-(3\.\d+\.\d+)-macos-\S+\s+(.+)", line)
            if match:
                ver, path = match.groups()
                series = ver.rsplit(".", 1)[0]
                versions.setdefault(series, []).append((ver, path))
        for entries in versions.values():
            latest = max((v for v, _ in entries), key=numbers)
            for current, path in entries:
                if path.startswith(str(HOME / ".local/share/uv/python/")):
                    report("Python uv", current, latest)
    if shutil.which("pyenv"):
        for v in run("pyenv", "versions", "--bare").splitlines():
            if re.fullmatch(r"3\.\d+\.\d+", v):
                report("Python pyenv", v, run("pyenv", "latest", "-k", v.rsplit(".", 1)[0]))


def azure(apply):
    if not shutil.which("az"):
        return
    installed = json.loads(run("az", "version", "-o", "json"))["extensions"]
    if not installed:
        return
    available = {e["name"]: e for e in json.loads(run("az", "extension", "list-available", "-o", "json"))}
    for name, old in sorted(installed.items()):
        if name not in available:
            print(f"pending Azure {name} fora do catálogo")
            continue
        new = available[name]["version"]
        if new == old:
            continue
        if available[name].get("preview") or not re.fullmatch(r"\d+\.\d+\.\d+", old):
            print(f"pending Azure {name} {old} vs {new} (prévia)")
            continue
        if numbers(new) <= numbers(old):
            continue
        # Só patches estáveis homologados. O instalador da CLI valida o pacote.
        if not apply or name != "azure-devops" or numbers(old)[:2] != numbers(new)[:2]:
            report("Azure " + name, old, new)
            continue
        src = HOME / ".azure/cliextensions" / name
        if os.getenv("AZURE_EXTENSION_DIR") or os.getenv("AZURE_CONFIG_DIR") or src.is_symlink():
            report("Azure " + name, old, new)
            continue
        backup = Path(tempfile.mkdtemp(dir=STATE, prefix="azure-backup-"))
        shutil.copytree(src, backup / name, symlinks=True)
        run("az", "extension", "add", "--name", name, "--version", new,
            "--upgrade", "--allow-preview", "false", timeout=180)
        actual = json.loads(run("az", "version", "-o", "json"))["extensions"][name]
        if actual != new:
            raise ValueError("versão não confirmada")
        run("az", "devops", "--help")
        print(f"changed Azure {name} {old} → {new}")


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if sys.platform != "darwin":
        return 0
    os.umask(0o077)
    if args.apply:
        STATE.mkdir(parents=True, exist_ok=True)
    failed = False
    checks = [("Tailscale", tailscale), ("T3", t3), ("Antigravity", antigravity),
              ("PM2", pm2), ("Actions Runner", runner), ("Python", python_versions),
              ("LinearMouse", lambda: appcast("LinearMouse", "https://linearmouse.app/appcast.xml", args.apply)),
              ("8BitDo", lambda: appcast("8BitDo Ultimate Software V2",
                                         "https://support.8bitdo.com/upfiles/Ultimate-Software-V2/appcast.xml", args.apply)),
              ("Azure", lambda: azure(args.apply))]
    for label, check in checks:
        try:
            check()
        except subprocess.CalledProcessError as exc:
            print(f"error {label} ({exc.cmd[0]}, código {exc.returncode})")
            failed = True
        except Exception as exc:
            print(f"error {label} ({type(exc).__name__})")
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
