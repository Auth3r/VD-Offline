"""Clean, bloat-free offline HTTP + Toz server host."""
import argparse
from contextlib import closing
import io
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import sys
import threading
import time
import traceback

from vd_server import TOOLS

if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from login_contract_server import LoopbackHTTPServer, handler_for  # noqa: E402
from vd_server.router import CleanWorldRouter  # noqa: E402
from vd_server.rules import StoryRules  # noqa: E402
from vd_server.session import serve_connection  # noqa: E402
from vd_server.state import GameStateStore  # noqa: E402


class EventLogger:
    def __init__(self, path: Path | None):
        self.path = path
        self.lock = threading.Lock()
        self.stream = None
        if path is not None:
            if path.suffix.lower() in (".sqlite3", ".sqlite", ".db"):
                raise ValueError(f"Refusing to open event log over database file: {path}")
            path.parent.mkdir(parents=True, exist_ok=True)
            self.stream = path.open("w", encoding="utf-8")

    def __call__(self, event: str, **fields) -> None:
        if self.stream is None:
            return
        try:
            payload = json.dumps({"event": event, "utc_ns": time.time_ns(), **fields}, allow_nan=False, default=str)
        except Exception:
            return
        with self.lock:
            if self.stream is None:
                return
            try:
                self.stream.write(payload + "\n")
                self.stream.flush()
            except OSError:
                try:
                    self.stream.close()
                except Exception:
                    pass
                self.stream = None

    def close(self) -> None:
        with self.lock:
            if self.stream is not None:
                try:
                    self.stream.close()
                except OSError:
                    pass
                self.stream = None


def _load_profile_config(
    profile: Path, account_db: Path, selection: Path
) -> tuple[dict[str, str], int]:
    config = json.loads(selection.read_text(encoding="utf-8"))
    if set(config) != {"local_profile", "slot_version", "slot_region"}:
        raise ValueError("Profile config must specify local_profile, slot_version, slot_region")
    if any(type(v) is not str for v in config.values()):
        raise ValueError("Profile config values must be strings")
    if re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", config["local_profile"]) is None:
        raise ValueError("Invalid local_profile account format")
    with closing(sqlite3.connect(account_db.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute(
            "SELECT uid FROM local_users WHERE account=?", (config["local_profile"],)
        ).fetchall()
    if len(rows) != 1:
        raise ValueError("Unique account UID required")
    return config, int(rows[0][0])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", "--target", dest="profile", type=Path, required=True)
    parser.add_argument("--ready-file", type=Path, required=True)
    parser.add_argument("--events-file", type=Path, default=None)
    parser.add_argument("--stop-file", type=Path, required=True)
    parser.add_argument("--account-db", type=Path, default=None)
    parser.add_argument("--local-profile", type=Path, default=None)
    parser.add_argument("--http-port", type=int, default=0)
    parser.add_argument("--toz-port", type=int, default=0)
    parser.add_argument("--track-sql", action="store_true")
    args = parser.parse_args()

    rules = StoryRules.load()
    profile = args.profile.resolve(strict=False)
    profile.mkdir(parents=True, exist_ok=True)
    account_db = (args.account_db or (profile / "accounts.private.sqlite3")).resolve(strict=False)
    selection = (args.local_profile or (profile / "local-profile.private.json")).resolve(strict=False)
    characters = profile / "characters.sqlite3"
    journal = profile / "gameplay-events.sqlite3"
    required = (selection, account_db, characters, journal)
    if not all(path.is_file() and path.stat().st_size for path in required):
        # The original Python entry point opens its logs before starting the host.
        allowed = {"launcher.log", "vd-server.stderr.log"} if (
            args.ready_file.resolve() == profile / "ready.json"
            and args.stop_file.resolve() == profile / "stop.flag"
        ) else set()
        if args.account_db or args.local_profile or any(
            entry.name not in allowed or not entry.is_file() for entry in profile.iterdir()
        ):
            raise ValueError("Incomplete save. Use a blank folder or restore a complete save.")
        # Exclusive creation keeps a partial or concurrently created profile intact.
        account = "vd-local-player"
        with selection.open("x", encoding="utf-8") as stream:
            json.dump({"local_profile": account, "slot_version": "", "slot_region": ""}, stream, indent=2)
        account_db.touch(exist_ok=False)
        with closing(sqlite3.connect(str(account_db))) as db:
            db.execute(
                "CREATE TABLE local_users ("
                "uid INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT NOT NULL UNIQUE)"
            )
            db.execute("INSERT INTO local_users(account) VALUES (?)", (account,))
            db.commit()
        # GameStateStore creates both schemas. The player creates the character in game.
        characters.touch(exist_ok=False)
        journal.touch(exist_ok=False)
    config, expected_uid = _load_profile_config(profile, account_db, selection)

    events = EventLogger(args.events_file.resolve() if args.events_file else None)
    stop_event = threading.Event()
    toz_ready = threading.Event()
    shared: dict = {}

    def toz_worker() -> None:
        store = None
        try:
            store = GameStateStore(profile, track_sql=args.track_sql)
            router = CleanWorldRouter(store, rules, expected_uid=expected_uid, emit=events)
            query_profile = {
                "version": config["slot_version"],
                "region": config["slot_region"],
            }
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
                if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                    listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                listener.bind(("127.0.0.1", args.toz_port))
                listener.listen(4)
                listener.settimeout(0.25)
                shared["toz_port"] = listener.getsockname()[1]
                toz_ready.set()
                while not stop_event.is_set():
                    try:
                        conn, _ = listener.accept()
                    except socket.timeout:
                        continue
                    if stop_event.is_set():
                        conn.close()
                        break
                    try:
                        with conn:
                            serve_connection(
                                conn,
                                store=store,
                                router=router,
                                query_profile=query_profile,
                                emit=events,
                                stop_event=stop_event,
                            )
                    except Exception as err:
                        events(
                            "connection_error",
                            error_type=type(err).__name__,
                            detail=str(err),
                        )
            if args.track_sql and store is not None:
                events(
                    "sql_summary",
                    sql_total=sum(store.sql_counts.values()),
                    sql_select=store.sql_counts.get("SELECT", 0),
                    sql_pragma=store.sql_counts.get("PRAGMA", 0),
                    sql_breakdown=dict(store.sql_counts),
                )
        except BaseException as err:
            shared["failed"] = True
            events(
                "toz_failed",
                error_type=type(err).__name__,
                traceback=traceback.format_exc(),
            )
            stop_event.set()
            toz_ready.set()
        finally:
            if store is not None:
                store.close()
            events("toz_stopped")

    thread = threading.Thread(target=toz_worker, name="vd-toz-server")
    thread.start()
    try:
        if not toz_ready.wait(15) or shared.get("failed"):
            raise RuntimeError("Toz listener failed to start")
        base_handler = handler_for(
            account_db,
            f"127.0.0.1:{shared['toz_port']}",
            local_profile=config["local_profile"],
        )

        class AccountRestrictedHandler(base_handler):
            def do_POST(self):
                lengths = self.headers.get_all("Content-Length", [])
                if (
                    self.path != "/login/Immigration_req"
                    or self.headers.get_all("Transfer-Encoding", [])
                    or len(lengths) != 1
                    or not lengths[0].isascii()
                    or not lengths[0].isdecimal()
                ):
                    return super().do_POST()
                if len(lengths[0]) > 10:
                    self.close_connection = True
                    return self.reply(413, {"error": "request_body_too_large"})
                cl = int(lengths[0])
                if cl > 65536:
                    self.close_connection = True
                    return self.reply(413, {"error": "request_body_too_large"})
                try:
                    self.connection.settimeout(5.0)
                    raw = self.rfile.read(cl)
                except (TimeoutError, OSError):
                    self.close_connection = True
                    return self.reply(408, {"error": "request_body_timeout"})
                if len(raw) != cl:
                    self.close_connection = True
                    return self.reply(400, {"error": "incomplete_request_body"})
                try:
                    payload = json.loads(raw)
                except (ValueError, UnicodeError, RecursionError):
                    payload = None
                if isinstance(payload, dict) and isinstance(payload.get("NPSN"), str):
                    if payload["NPSN"] not in ("", config["local_profile"]):
                        self.close_connection = True
                        return self.reply(400, {"error": "invalid_local_account"})
                original = self.rfile
                self.rfile = io.BytesIO(raw)
                try:
                    return super().do_POST()
                finally:
                    self.rfile = original

        with LoopbackHTTPServer(("127.0.0.1", args.http_port), AccountRestrictedHandler) as http:
            http.timeout = 0.25
            ready = {
                "status": "ready",
                "pid": os.getpid(),
                "http_port": http.server_port,
                "toz_port": shared["toz_port"],
                "profile": str(profile),
                "game_started": False,
            }
            args.ready_file.parent.mkdir(parents=True, exist_ok=True)
            args.ready_file.write_text(json.dumps(ready, indent=2) + "\n", encoding="utf-8")
            events("host_ready", http_port=http.server_port, toz_port=shared["toz_port"])
            while not stop_event.is_set():
                if args.stop_file.exists():
                    events("host_stop_requested")
                    stop_event.set()
                    break
                http.handle_request()
    finally:
        stop_event.set()
        thread.join(10)
        events("host_stopped")
        events.close()
    return int(bool(shared.get("failed")))


if __name__ == "__main__":
    raise SystemExit(main())
