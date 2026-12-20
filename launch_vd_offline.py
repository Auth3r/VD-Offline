"""VD-Offline quick launcher (vd_server.host + zero-WinDbg ctypes client)."""
from __future__ import annotations

import argparse
import ctypes
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

from win_launcher import launch_game_with_patches

ROOT = Path(__file__).resolve().parent
DEFAULT_PROFILE = ROOT / "saves" / "live-play"
HTTP_PORT, TOZ_PORT = 27080, 27081
GAME_REL = Path("Vindictus/Binaries/Win64/Vindictus.exe")
CONFIG_LOCAL = ROOT / "config.local.json"


def resolve_game_exe(cli_path: Path | None = None) -> Path:
    candidates: list[Path] = []
    if cli_path is not None:
        candidates.append(cli_path)
    env_exe = os.environ.get("VD_GAME_EXE", "").strip()
    if env_exe:
        candidates.append(Path(env_exe))
    if CONFIG_LOCAL.is_file():
        try:
            cfg = json.loads(CONFIG_LOCAL.read_text(encoding="utf-8"))
            if isinstance(cfg, dict) and cfg.get("game_exe"):
                candidates.append(Path(str(cfg["game_exe"])))
        except Exception:
            pass
    # Placed inside game root OR side-by-side with game folder
    candidates.extend([
        ROOT / GAME_REL,
        ROOT.parent / GAME_REL,
        ROOT.parent / "Vindictus Defying Fate Demo" / GAME_REL,
    ])
    for drv in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        root_drv = Path(f"{drv}:\\")
        if root_drv.exists():
            candidates.append(root_drv / "Vindictus Defying Fate Demo" / GAME_REL)
            candidates.append(root_drv / "SteamLibrary/steamapps/common/Vindictus Defying Fate Demo" / GAME_REL)
            candidates.append(root_drv / "Program Files (x86)/Steam/steamapps/common/Vindictus Defying Fate Demo" / GAME_REL)
    for c in candidates:
        if c.is_file():
            return c.resolve()
    return (candidates[0] if candidates else ROOT.parent / "Vindictus Defying Fate Demo" / GAME_REL)


def game_ini_for(game_exe: Path) -> Path:
    return game_exe.parents[2] / "Config" / "UserGame.ini"


DEFAULTS = (
    "[/Script/Vindictus.VinSettingLocal]\r\nVersion=5\r\nResolutionSizeX=1600\r\nResolutionSizeY=900\r\n"
    "LastUserConfirmedResolutionSizeX=1600\r\nLastUserConfirmedResolutionSizeY=900\r\n"
    "FullscreenMode=2\r\nLastConfirmedFullscreenMode=2\r\nPreferredFullscreenMode=1\r\n"
    "[Internationalization]\r\nLanguage=zh-Hans\r\nLocale=zh-Hans\r\n"
).encode("ascii")
NO_WIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _paths(profile: Path) -> dict[str, Path]:
    return {
        "ready": profile / "ready.json",
        "stop": profile / "stop.flag",
        "events": profile / "events-latest.jsonl",
        "log": profile / "launcher.log",
        "stderr": profile / "vd-server.stderr.log",
    }


def log(log_file: Path, msg: str) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    try:
        print(line, flush=True)
    except Exception:
        pass
    try:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with log_file.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def msgbox(title: str, text: str, icon: int = 0x10) -> None:
    try:
        ctypes.windll.user32.MessageBoxW(0, text, title, icon)
    except Exception:
        pass


def py_exe() -> Path:
    p = Path(sys.executable)
    if p.name.lower() == "pythonw.exe" and p.with_name("python.exe").exists():
        return p.with_name("python.exe")
    return p


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        out = subprocess.check_output(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
            creationflags=NO_WIN, text=True, errors="ignore",
        )
        return str(pid) in out
    except Exception:
        return False


def port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def endpoints_ok() -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{HTTP_PORT}/endpoints.json", timeout=2) as r:
            if r.status != 200:
                return False
            data = json.loads(r.read().decode("utf-8"))
            return isinstance(data, dict) and bool(data)
    except Exception:
        return False


def _terminate_proc(proc, timeout: float = 5.0) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
            proc.wait(timeout=3.0)
        except Exception:
            pass
    except Exception:
        pass


def game_running() -> bool:
    try:
        out = subprocess.check_output(
            ["tasklist", "/FI", "IMAGENAME eq Vindictus.exe", "/NH"],
            creationflags=NO_WIN, text=True, errors="ignore",
        )
        return "Vindictus.exe" in out
    except Exception:
        return False


def _read_ready(ready_file: Path) -> dict | None:
    if not ready_file.is_file():
        return None
    try:
        data = json.loads(ready_file.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _matches_running_profile(ready_file: Path, profile: Path) -> bool:
    info = _read_ready(ready_file)
    if not info or info.get("status") != "ready":
        return False
    try:
        same_prof = Path(str(info.get("profile", ""))).resolve() == profile.resolve()
    except Exception:
        same_prof = False
    return (
        same_prof
        and int(info.get("http_port", -1)) == HTTP_PORT
        and int(info.get("toz_port", -1)) == TOZ_PORT
        and pid_alive(int(info.get("pid", 0)))
        and port_open(TOZ_PORT)
        and endpoints_ok()
    )


def ensure_user_game_ini(game_ini: Path, http_port: int, log_file: Path) -> None:
    target_line = f'EndPointJsonUrl="http://127.0.0.1:{http_port}/endpoints.json"'
    section_header = "[/Script/Vindictus.VinReleaseEnvironment]"
    if not game_ini.is_file():
        game_ini.parent.mkdir(parents=True, exist_ok=True)
        game_ini.write_text(f"{section_header}\r\n{target_line}\r\n", encoding="utf-8")
        log(log_file, f"Created UserGame.ini -> 127.0.0.1:{http_port}: {game_ini}")
        return
    raw = game_ini.read_text(encoding="utf-8-sig", errors="replace")
    if f"127.0.0.1:{http_port}" in raw:
        return
    backup = game_ini.with_name(game_ini.name + ".vd_backup")
    if not backup.exists():
        shutil.copy2(game_ini, backup)
        log(log_file, f"Backed up UserGame.ini -> {backup.name}")
    lines = raw.splitlines()
    out: list[str] = []
    in_section = False
    replaced = False
    found_section = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_section and not replaced:
                out.append(target_line)
                replaced = True
            in_section = (stripped.lower() == section_header.lower())
            if in_section:
                found_section = True
            out.append(line)
            continue
        if in_section and stripped.lower().startswith("endpointjsonurl="):
            out.append(target_line)
            replaced = True
            continue
        out.append(line)
    if found_section and not replaced:
        out.append(target_line)
    elif not found_section:
        if out and out[-1].strip():
            out.append("")
        out.append(section_header)
        out.append(target_line)
    game_ini.write_text("\r\n".join(out) + "\r\n", encoding="utf-8")
    log(log_file, f"Auto-configured UserGame.ini -> 127.0.0.1:{http_port}: {game_ini}")


def ensure_dependencies(log_file: Path) -> None:
    try:
        import cryptography  # noqa: F401
        return
    except ImportError:
        pass
    msg = "检测到缺少 Python 依赖 cryptography，正在自动安装（首次运行需要联网）..."
    print(msg, flush=True)
    log(log_file, "Installing missing dependency: cryptography")
    req = ROOT / "requirements.txt"
    cmd = [str(py_exe()), "-m", "pip", "install", "--disable-pip-version-check"]
    cmd += (["-r", str(req)] if req.is_file() else ["cryptography>=41.0.0"])
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip()[-1500:]
        raise RuntimeError(
            "自动安装依赖 cryptography 失败。请联网后手动运行:\n"
            f"  {py_exe()} -m pip install cryptography\n\n"
            f"输出:\n{tail}"
        )
    log(log_file, "Dependency cryptography installed successfully")


def preflight(profile: Path, game_exe: Path, log_file: Path) -> None:
    profile.mkdir(parents=True, exist_ok=True)
    ensure_dependencies(log_file)
    game_ini = game_ini_for(game_exe)
    if not game_exe.is_file():
        raise RuntimeError(
            f"未找到游戏程序 Vindictus.exe（当前: {game_exe}）。"
            "请把本文件夹放到游戏目录旁，或在 config.local.json 中设置 game_exe，或加 --game-exe 参数。"
        )
    ensure_user_game_ini(game_ini, HTTP_PORT, log_file)
    local_app = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app:
        uini = Path(local_app) / "Vindictus/Saved/Config/Windows/GameUserSettings.ini"
        if not uini.exists():
            uini.parent.mkdir(parents=True, exist_ok=True)
            uini.write_bytes(DEFAULTS)


def start_server(profile: Path, paths: dict[str, Path]):
    if _matches_running_profile(paths["ready"], profile):
        log(paths["log"], f"Reusing matching vd_server for {profile}")
        return None, False, None
    if endpoints_ok() or port_open(HTTP_PORT) or port_open(TOZ_PORT):
        raise RuntimeError(f"Ports {HTTP_PORT}/{TOZ_PORT} busy by another process/profile")
    for f in (paths["stop"], paths["ready"]):
        f.unlink(missing_ok=True)
    cmd = [
        str(py_exe()), "-m", "vd_server.host", "--profile", str(profile),
        "--ready-file", str(paths["ready"]), "--events-file", str(paths["events"]),
        "--stop-file", str(paths["stop"]), "--http-port", str(HTTP_PORT), "--toz-port", str(TOZ_PORT),
    ]
    stderr_fh = paths["stderr"].open("w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(cmd, cwd=str(ROOT), creationflags=NO_WIN, stdout=subprocess.DEVNULL, stderr=stderr_fh)
    for _ in range(75):
        if proc.poll() is not None:
            stderr_fh.close()
            err = paths["stderr"].read_text(encoding="utf-8", errors="replace").strip()[-4000:]
            raise RuntimeError(f"vd_server exited {proc.returncode}: {err}")
        info = _read_ready(paths["ready"])
        if info and info.get("status") == "ready" and int(info.get("pid", 0)) == proc.pid and endpoints_ok():
            log(paths["log"], f"vd_server ready pid={proc.pid} profile={profile}")
            return proc, True, stderr_fh
        time.sleep(0.2)
    _terminate_proc(proc)
    paths["ready"].unlink(missing_ok=True)
    stderr_fh.close()
    raise RuntimeError("vd_server ready timeout")


def stop_server(proc, owned: bool, stderr_fh, paths: dict[str, Path]) -> None:
    try:
        if owned and proc is not None:
            try:
                paths["stop"].write_text("stop\n", encoding="utf-8")
                proc.wait(timeout=10)
                log(paths["log"], f"vd_server stopped cleanly (exit={proc.returncode})")
            except subprocess.TimeoutExpired:
                _terminate_proc(proc)
            finally:
                paths["stop"].unlink(missing_ok=True)
    finally:
        if stderr_fh is not None:
            try:
                stderr_fh.close()
            except Exception:
                pass


def main() -> int:
    ap = argparse.ArgumentParser(description="VD-Offline quick launcher")
    ap.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    ap.add_argument("--game-exe", type=Path, default=None, help="Path to Vindictus.exe")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--console", action="store_true")
    args = ap.parse_args()
    game_exe = resolve_game_exe(args.game_exe)
    profile = args.profile.resolve()
    paths = _paths(profile)
    gui = sys.executable.lower().endswith("pythonw.exe") and not args.check
    proc, owned, stderr_fh = None, False, None
    try:
        banner = (
            "VD-Offline Demo Preview | 开源免费社区版（Echo Works / Auth3r）\n"
            "仅供学习与交流，严禁倒卖。如你是付费购得服务端，请立即申请退款。"
        )
        if not gui:
            print(banner)
        log(paths["log"], "VD-Offline Demo Preview | Free community build by Echo Works / Auth3r (Not for resale)")
        preflight(profile, game_exe, paths["log"])
        if not args.check and game_running():
            log(paths["log"], "Game already running")
            if gui:
                msgbox("VD-Offline", "Vindictus.exe 已在运行中。", 0x40)
            return 0
        proc, owned, stderr_fh = start_server(profile, paths)
        if args.check:
            log(paths["log"], "CHECK_OK")
            return 0
        rc = launch_game_with_patches(
            game_exe,
            args=("-nosteam", "-textconfig"),
            cwd=game_exe.parent,
            log_fn=lambda msg: log(paths["log"], msg),
        )
        log(paths["log"], f"Game exited (rc={rc})")
        return 0
    except Exception as e:
        log(paths["log"], f"ERROR: {e}")
        if gui:
            msgbox("VD-Offline 启动失败", f"{e}\n\n日志: {paths['log']}", 0x10)
        return 1
    finally:
        stop_server(proc, owned, stderr_fh, paths)


if __name__ == "__main__":
    raise SystemExit(main())
