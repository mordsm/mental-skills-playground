"""Repair the Mental Skills Playground tunnel origin while keeping the deployed workers.dev address fixed."""

import argparse
import json
import os
import re
import shutil
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".runtime"
STATE = RUNTIME / "cloudflare.json"
SYNCED = RUNTIME / "permanent-origin-synced.txt"
HIDDEN = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
PUBLIC = "https://mental-skills-playground.chef-mind.workers.dev"
LOCAL_ORIGIN = "http://127.0.0.1:8010"
origin_failures = 0


def run(args, **kwargs):
    return subprocess.run(
        args,
        check=False,
        cwd=ROOT,
        creationflags=HIDDEN,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **kwargs,
    )


def healthy(url: str | None) -> bool:
    if not url or not (
        url in (LOCAL_ORIGIN, PUBLIC) or re.fullmatch(r"https://[a-z0-9-]+\.trycloudflare\.com", url)
    ):
        return False
    res = run(["curl.exe", "-s", "--max-time", "7", f"{url}/api/health"], timeout=10)
    if res.returncode == 0 and '"mental-skills-playground"' in (res.stdout or ""):
        return True
    return False


def status(phase: str, **details) -> None:
    RUNTIME.mkdir(exist_ok=True)
    (RUNTIME / "cloudflare-watchdog.json").write_text(
        json.dumps(
            {"pid": os.getpid(), "phase": phase, "checked_at": datetime.now(UTC).isoformat(), "public_url": PUBLIC, **details}
        ),
        encoding="utf-8",
    )


def ensure_local_backend() -> bool:
    if healthy(LOCAL_ORIGIN):
        return True
    python_exe = ROOT / ".venv/Scripts/python.exe"
    if not python_exe.exists():
        return False
    RUNTIME.mkdir(exist_ok=True)
    out_log = RUNTIME / "msp-backend.out.log"
    err_log = RUNTIME / "msp-backend.err.log"
    with out_log.open("a", encoding="utf-8") as out, err_log.open("a", encoding="utf-8") as err:
        subprocess.Popen(
            [str(python_exe), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8010"],
            cwd=ROOT,
            stdout=out,
            stderr=err,
            creationflags=HIDDEN,
        )
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if healthy(LOCAL_ORIGIN):
            return True
        time.sleep(1)
    return healthy(LOCAL_ORIGIN)


def restart(state: dict) -> dict:
    old_pid = int(state.get("process_id", 0))
    if old_pid:
        started = state.get("started_at", "")
        if re.fullmatch(r"[0-9T:.+Z-]+", started):
            script = (
                f"$p=Get-Process -Id {old_pid} -ErrorAction SilentlyContinue;"
                f"if($p -and $p.ProcessName -eq 'cloudflared'){{"
                f"Stop-Process -Id {old_pid} -Force}}"
            )
            run(["powershell.exe", "-NoProfile", "-Command", script], timeout=10)

    executable = shutil.which("cloudflared") or "C:/Program Files (x86)/cloudflared/cloudflared.exe"
    stamp = str(time.time_ns())
    out_path, err_path = RUNTIME / f"origin-{stamp}.out.log", RUNTIME / f"origin-{stamp}.err.log"
    with out_path.open("w", encoding="utf-8") as out, err_path.open("w", encoding="utf-8") as err:
        process = subprocess.Popen(
            [
                executable,
                "tunnel",
                "--no-autoupdate",
                "--protocol",
                "quic",
                "--edge-ip-version",
                "4",
                "--url",
                LOCAL_ORIGIN,
            ],
            cwd=ROOT,
            stdout=out,
            stderr=err,
            creationflags=HIDDEN,
        )
    metadata = run(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            f"$p=Get-Process -Id {process.pid};@{{process_id=$p.Id;executable=$p.Path;started_at=$p.StartTime.ToUniversalTime().ToString('o')}}|ConvertTo-Json -Compress",
        ],
        timeout=10,
    )
    state = {
        **json.loads(metadata.stdout),
        "origin": LOCAL_ORIGIN,
        "url": "",
        "stdout_log": str(out_path),
        "stderr_log": str(err_path),
    }
    STATE.write_text(json.dumps(state), encoding="utf-8")
    deadline = time.monotonic() + 50
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Connector exited before becoming available")
        text = err_path.read_text(encoding="utf-8", errors="replace")
        match = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", text)
        if match and "Registered tunnel connection" in text:
            state["url"] = match.group()
            STATE.write_text(json.dumps(state), encoding="utf-8")
            if healthy(state["url"]):
                return state
        time.sleep(2)
    raise RuntimeError("New origin did not pass its health check")


def synchronize(origin: str) -> None:
    chef_npx = Path("C:/workspace/chef_mind/.runtime/npm-cache/_npx")
    choices = list(chef_npx.glob("*/node_modules/wrangler/bin/wrangler.js")) if chef_npx.exists() else []
    cli = next(
        (
            path
            for path in choices
            if json.loads((path.parent.parent / "package.json").read_text(encoding="utf-8"))["version"] == "4.152.0"
        ),
        None,
    )
    if cli:
        cmd = [
            "node",
            str(cli),
            "secret",
            "put",
            "MSP_ORIGIN",
            "--config",
            str(ROOT / "infra/cloudflare-gateway/wrangler.jsonc"),
        ]
    else:
        cmd = [
            "npx.cmd",
            "--yes",
            "wrangler@4.152.0",
            "secret",
            "put",
            "MSP_ORIGIN",
            "--config",
            str(ROOT / "infra/cloudflare-gateway/wrangler.jsonc"),
        ]
    result = run(cmd, input=origin + "\n", timeout=60)
    if result.returncode != 0:
        raise RuntimeError(f"Gateway update failed: {result.stderr or result.stdout}")
    SYNCED.write_text(origin, encoding="ascii")
    (RUNTIME / "permanent-cloudflare-url.txt").write_text(PUBLIC, encoding="ascii")


def cycle() -> None:
    global origin_failures
    if not ensure_local_backend():
        status("waiting_for_local_msp")
        return
    state = json.loads(STATE.read_text(encoding="utf-8-sig")) if STATE.exists() else {}
    if not healthy(state.get("url")):
        origin_failures += 1
        if origin_failures < 2 and state.get("url"):
            status("confirming_origin_failure", consecutive_failures=origin_failures)
            return
        status("repairing_origin")
        state = restart(state)
    origin_failures = 0
    origin = state["url"]
    if not SYNCED.exists() or SYNCED.read_text(encoding="ascii", errors="ignore").strip() != origin:
        synchronize(origin)
    if not healthy(PUBLIC):
        status("repairing_public_gateway", origin=origin)
        synchronize(origin)
        time.sleep(2)
        if not healthy(PUBLIC):
            status("waiting_for_public_gateway", origin=origin)
            return
    status("connected", origin=origin)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    RUNTIME.mkdir(exist_ok=True)
    os.environ["NODE_USE_SYSTEM_CA"] = "1"
    os.environ["WRANGLER_SEND_METRICS"] = "false"

    with (RUNTIME / "cloudflare-watchdog.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            if not lock.read(1):
                lock.write(b"0")
                lock.flush()
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise SystemExit("A Mental Skills Playground Cloudflare keepalive is already running")
        while True:
            try:
                cycle()
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
                status("retrying", error_type=type(error).__name__, detail=str(error))
                if not args.watch:
                    raise
            if not args.watch:
                break
            time.sleep(30)


if __name__ == "__main__":
    main()
