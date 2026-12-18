"""Exercita o fluxo de cron sem instalar pacotes nem enviar avisos."""
import subprocess
import sys
import tempfile
from pathlib import Path


def test_update():
    if sys.platform != "darwin":
        return
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        bin_dir = home / ".local/bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "jq").symlink_to("/opt/homebrew/bin/jq")
        script = Path(__file__).with_name("mac-daily-update.zsh")
        text = script.read_text().replace("/opt/homebrew/bin:/opt/homebrew/sbin:", "")
        local = bin_dir / "daily"
        local.write_text(text)
        for name, body in {
            "brew": "exit 0", "npm": "echo '{}'", "timeout": 'shift; exec "$@"',
            "version-check-mac.sh": 'echo "$$ 1 pip:speech" >> "$HOME/logs/version-check-history.tsv"',
            "disk-cleanup.sh": "exit 0",
        }.items():
            stub = bin_dir / name
            stub.write_text("#!/bin/sh\n" + body + "\n")
            stub.chmod(0o700)
        (bin_dir / "chrome-extensions-check").write_text("raise SystemExit(1)")
        helper = bin_dir / "mac-update-extras.py"
        helper.write_text('print("pending T3 nightly 20261215.6253 → 20261218.6399")\nprint("changed Example")')
        env = {"HOME": tmp, "PATH": "/usr/bin:/bin", "LC_ALL": "en_US.UTF-8"}
        state = home / ".local/state/mac-daily-update"
        for _ in range(2):
            assert subprocess.run(["/bin/zsh", local], env=env).returncode == 0, (home / "logs/daily-update-latest.log").read_text()
            result = (state / "last-summary").read_text()
            for expected in ("Chrome:", "Python/voz", "T3 nightly", "Atualizado: Example"):
                assert expected in result, result
        helper.write_text('print("error provider")\nraise SystemExit(1)')
        assert subprocess.run(["/bin/zsh", local], env=env).returncode != 0
        assert "Falhas: provider" in (state / "last-summary").read_text()


if __name__ == "__main__":
    test_update()
