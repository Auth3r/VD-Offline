"""Loopback-only protocol experiment. NOT a working game server or client login fix.

Models the statically recovered Immigration JSON boundary. No platform credentials
are verified, stored, printed, or transmitted. The Toz game protocol is absent.
"""
import argparse
import json
import re
import sqlite3
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from run_control import CURRENT_RUN, DEFAULT_STATE, check_run, require_run

PROJECT = Path(__file__).resolve().parents[1]
REQUIRED = ('NPSN', 'NpToken', 'NpaCode', 'CountryCode')


class LoopbackHTTPServer(ThreadingHTTPServer):
    """Prevent a second Windows lab process from sharing the same listener."""
    allow_reuse_address = False

    def server_bind(self):
        if self.server_address[0] != '127.0.0.1':
            raise ValueError('This laboratory may bind only to IPv4 loopback')
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

def handler_for(database, game_address, *, read_timeout=5.0, local_profile=None):
    if local_profile is not None and (not isinstance(local_profile, str) or re.fullmatch(r'[A-Za-z0-9_.-]{1,64}', local_profile) is None):
        raise ValueError('Explicit local profile must use 1-64 ASCII letters, digits, dots, underscores or hyphens')
    class Handler(BaseHTTPRequestHandler):
        server_version = 'VDOfflineContractLab/0.1'

        def setup(self):
            super().setup()
            self.connection.settimeout(read_timeout)

        def log_message(self, *_):
            pass  # Do not record identifiers, tokens, bodies, or arbitrary URL values.

        def reply(self, status, value):
            body = json.dumps(value, ensure_ascii=False).encode('utf-8')
            try:
                self.send_response(status)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(body)
            except (ConnectionError, socket.timeout):
                self.close_connection = True

        def do_GET(self):
            if self.path == '/health':
                self.reply(200, {'mode': 'contract-lab', 'gameProtocolImplemented': False,
                                 'realClientVerified': False, 'syntheticEndpointCatalog': True,
                                 'explicitLocalProfileEnabled': local_profile is not None})
            elif self.path == '/endpoints.json':
                # 145696650 selects branch (default "main"), region (fallback "ETC"),
                # then "URL". Values here are synthetic loopback laboratory values.
                base = f'http://127.0.0.1:{self.server.server_port}'
                self.reply(200, {'main': {'KR': {'URL': base}, 'ETC': {'URL': base}}})
            else:
                self.reply(404, {'error': 'lab_route_not_found'})

        def do_POST(self):
            if self.path != '/login/Immigration_req':
                self.reply(404, {'error': 'lab_route_not_found'})
                return
            lengths = self.headers.get_all('Content-Length', [])
            if self.headers.get_all('Transfer-Encoding', []) or len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal():
                self.reply(400, {'error': 'invalid_length'})
                return
            length_text = lengths[0].lstrip('0') or '0'
            # Bound conversion as well as allocation; arbitrary digit counts must not raise.
            length = int(length_text) if len(length_text) <= 5 else 65537
            if not 0 < length <= 65536:
                self.reply(413, {'error': 'lab_body_limit'})
                return
            try:
                raw = self.rfile.read(length)
            except socket.timeout:
                self.reply(408, {'error': 'lab_read_timeout'})
                return
            if len(raw) != length:
                self.reply(400, {'error': 'incomplete_body'})
                return
            try:
                payload = json.loads(raw)
            except (ValueError, UnicodeError, RecursionError):
                self.reply(400, {'error': 'invalid_json'})
                return
            if not isinstance(payload, dict) or any(not isinstance(payload.get(k), str) for k in REQUIRED):
                self.reply(400, {'error': 'lab_requires_four_string_fields'})
                return
            try:
                for key in REQUIRED:
                    payload[key].encode('utf-8', errors='strict')
            except UnicodeError:
                self.reply(400, {'error': 'lab_invalid_unicode'})
                return
            # Four JSON string types are recovered. Account validation/limits are local policy.
            account = payload['NPSN']
            if not account and local_profile is not None:
                # The inspected NotUseToy path clears these cached platform strings.
                # An explicitly selected local save profile supplies a local identity only.
                if payload['NpToken'] or payload['NpaCode']:
                    self.reply(400, {'error': 'lab_local_profile_requires_empty_platform_fields'})
                    return
                account = local_profile
            if not account or len(account) > 256:
                self.reply(400, {'error': 'lab_invalid_local_account'})
                return
            try:
                with sqlite3.connect(database, timeout=1.0) as db:
                    db.execute('CREATE TABLE IF NOT EXISTS local_users (uid INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT NOT NULL UNIQUE)')
                    cursor = db.execute('INSERT OR IGNORE INTO local_users(account) VALUES (?)', (account,))
                    is_new = cursor.rowcount == 1
                    uid = db.execute('SELECT uid FROM local_users WHERE account=?', (account,)).fetchone()[0]
            except sqlite3.Error:
                self.reply(503, {'error': 'lab_storage_unavailable'})
                return
            self.reply(200, {'result': 'SUCCESS', 'UID': str(uid), 'NpaCode': payload['NpaCode'],
                             'ConnectionString': game_address, 'isNewUser': is_new})
    return Handler

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=27080)
    parser.add_argument('--db', type=Path, default=PROJECT / 'runtime/contract-lab/local-users.sqlite3')
    parser.add_argument('--local-profile', help='Explicit local save identity for empty NotUseToy fields; no platform authentication')
    parser.add_argument('--run-state',type=Path,default=DEFAULT_STATE)
    parser.add_argument('--run-id',default=CURRENT_RUN)
    args = parser.parse_args()
    require_run(args.run_state,args.run_id)
    db = args.db.resolve()
    if not db.is_relative_to(PROJECT):
        parser.error('Database must remain inside the F-drive project directory')
    db.parent.mkdir(parents=True, exist_ok=True)
    # Experimental address only; this program does not listen on the game port.
    try:
        handler = handler_for(db, '127.0.0.1:27081', local_profile=args.local_profile)
    except ValueError as error:
        parser.error(str(error))
    server = LoopbackHTTPServer(('127.0.0.1', args.port), handler)
    server.timeout = 1.0
    print(f'Contract experiment: http://127.0.0.1:{server.server_port}; NOT a working game server.', flush=True)
    try:
        while check_run(args.run_state,args.run_id)['allowed']:
            server.handle_request()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

if __name__ == '__main__':
    main()
