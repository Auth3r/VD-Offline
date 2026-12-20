"""VD-Offline quick launcher (vd_server.host + CDB client)."""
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

ROOT = Path(__file__).resolve().parent
DEFAULT_PROFILE = ROOT / "saves" / "live-play"
HTTP_PORT, TOZ_PORT = 27080, 27081
GAME_REL = Path("Vindictus/Binaries/Win64/Vindictus.exe")
CONFIG_LOCAL = ROOT / "config.local.json"
CDB_SCRIPT = ROOT / "scripts" / "cdb-resumed-local-probe.txt"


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
        "cdb_log": profile / "cdb-latest.log",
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


def find_cdb() -> Path | None:
    for name in ("cdbX64.exe", "cdb.exe"):
        found = shutil.which(name)
        if found:
            return Path(found)
    local_app = os.environ.get("LOCALAPPDATA", "").strip()
    cands = [Path(r"C:\Program Files (x86)\Windows Kits\10\Debuggers\x64\cdb.exe")]
    if local_app:
        cands.insert(0, Path(local_app) / "Microsoft/WindowsApps/cdbX64.exe")
    for cand in cands:
        if cand.exists():
            return cand
    return None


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


def preflight(profile: Path, game_exe: Path) -> Path:
    game_ini = game_ini_for(game_exe)
    cdb = find_cdb()
    errs = [m for ok, m in (
        (profile.is_dir(), f"存档目录不存在: {profile}"),
        ((profile / "characters.sqlite3").is_file(), f"缺少 characters.sqlite3: {profile}"),
        ((profile / "gameplay-events.sqlite3").is_file(), f"缺少 gameplay-events.sqlite3: {profile}"),
        (game_exe.is_file(), f"未找到游戏程序 Vindictus.exe（当前: {game_exe}）。请把本文件夹放到游戏目录旁，或在 config.local.json 中设置 game_exe，或加 --game-exe 参数。"),
        (game_ini.is_file(), f"游戏配置不存在: {game_ini}"),
        (CDB_SCRIPT.is_file(), f"CDB 脚本不存在: {CDB_SCRIPT}"),
        (cdb is not None, "未找到 cdbX64.exe / cdb.exe（请安装 Windows Debugging Tools / WinDbg）"),
    ) if not ok]
    if errs:
        raise RuntimeError("\n".join(errs))
    if f"127.0.0.1:{HTTP_PORT}" not in game_ini.read_text(encoding="utf-8", errors="replace"):
        raise RuntimeError(f"UserGame.ini 未指向 127.0.0.1:{HTTP_PORT}: {game_ini}")
    local_app = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app:
        uini = Path(local_app) / "Vindictus/Saved/Config/Windows/GameUserSettings.ini"
        if not uini.exists():
            uini.parent.mkdir(parents=True, exist_ok=True)
            uini.write_bytes(DEFAULTS)
    return cdb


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
            err = paths["stderr"].read_text(encoding="utf-8", errors="replace")[:500]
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
        cdb = preflight(profile, game_exe)
        if not args.check and game_running():
            log(paths["log"], "Game already running")
            if gui:
                msgbox("VD-Offline", "Vindictus.exe 已在运行中。", 0x40)
            return 0
        proc, owned, stderr_fh = start_server(profile, paths)
        if args.check:
            log(paths["log"], "CHECK_OK")
            return 0
        cmd = [str(cdb), "-G", "-c", f"$<{CDB_SCRIPT}", "-logo", str(paths["cdb_log"]), str(game_exe), "-nosteam", "-textconfig"]
        log(paths["log"], "Launch: " + " ".join(cmd))
        rc = subprocess.Popen(cmd, cwd=str(game_exe.parent), creationflags=0 if args.console else NO_WIN).wait()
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
