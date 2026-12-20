"""Fail-closed run guard; stale callbacks never mutate the current run."""
import argparse
import hashlib
import json
import os
import tempfile
from functools import lru_cache
from datetime import datetime, timezone
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_STATE = PROJECT / 'artifacts/reverse-cases/CASE-20261122-01/run.json'
CURRENT_RUN = 'vd-offline-20261122-174025-hkt'


@lru_cache(maxsize=1)
def _windows_file_api():
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.GetFileSizeEx.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_longlong)]
    kernel.GetFileSizeEx.restype = wintypes.BOOL
    kernel.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    kernel.ReadFile.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    return ctypes, wintypes, kernel


def _read_marker_bytes(path):
    """Read one current file handle, permitting concurrent atomic replacement.

    Windows CRT file opens can transiently deny read/delete during replacement.
    Share-delete is file access coordination, not cached authorization or retry.
    Every I/O/JSON failure still rejects the run immediately.
    """
    if os.name != 'nt':
        return Path(path).read_bytes()
    ctypes, wintypes, kernel = _windows_file_api()
    handle = kernel.CreateFileW(str(Path(path).resolve()), 0x80000000,
        0x1 | 0x2 | 0x4, None, 3, 0x80, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        size = ctypes.c_longlong()
        if not kernel.GetFileSizeEx(handle, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        if not 0 <= size.value <= 1024 * 1024:
            raise ValueError('Run marker exceeds read bound')
        buffer = ctypes.create_string_buffer(size.value + 1)
        count = wintypes.DWORD()
        if not kernel.ReadFile(handle, buffer, size.value + 1, ctypes.byref(count), None):
            raise ctypes.WinError(ctypes.get_last_error())
        if count.value != size.value:
            raise ValueError('Run marker size changed during read')
        return buffer.raw[:count.value]
    finally:
        kernel.CloseHandle(handle)

def evaluate(state, worker_run_id, *, now=None, callback_run_id=None):
    now = now or datetime.now(timezone.utc)
    stale = callback_run_id is not None and callback_run_id != state.get('run_id')
    try:
        deadline = datetime.fromisoformat(state['deadline'])
        if deadline.tzinfo is None or now.tzinfo is None:
            raise ValueError('Timezone is required')
        if not isinstance(state['cancelled'], bool) or not isinstance(state['run_id'], str):
            raise ValueError('Invalid run state')
    except (KeyError, TypeError, ValueError):
        return {'allowed':False,'reason':'invalid_state','ignore_callback':stale}
    if state['cancelled']:
        reason = 'cancelled'
    elif now >= deadline:
        reason = 'deadline'
    elif state['run_id'] != worker_run_id:
        reason = 'superseded_run'
    elif state.get('status') != 'active':
        reason = 'inactive_run'
    else:
        reason = 'active'
    return {'allowed':reason=='active','reason':reason,'ignore_callback':stale}

def check_run(path=DEFAULT_STATE, worker_run_id=CURRENT_RUN, **kwargs):
    try:
        state = json.loads(_read_marker_bytes(path).decode('utf-8-sig'))
        if not isinstance(state,dict): raise ValueError('Invalid state')
        return evaluate(state,worker_run_id,**kwargs)
    except (OSError,ValueError,TypeError):
        return {'allowed':False,'reason':'unreadable_state','ignore_callback':False}

def require_run(path=DEFAULT_STATE, worker_run_id=CURRENT_RUN):
    decision=check_run(path,worker_run_id)
    if not decision['allowed']:
        raise RuntimeError('Run is not authorized to continue: '+decision['reason'])
    return decision


# Checkpoints may describe work, but cannot grant authority or undo a stop.
CONTROL_FIELDS = frozenset({'run_id', 'cancelled', 'status', 'deadline'})


def update_checkpoint(changes, *, expected_sha256, path=DEFAULT_STATE,
                      worker_run_id=CURRENT_RUN):
    """Publish metadata atomically under a cooperative writer lock and CAS.

    Readers remain fail-closed. All writers must serialize through this entry
    or the same lock; archived ad-hoc checkpoint scripts must not be rerun.
    Control changes require a separate explicitly authorized publication.
    """
    import msvcrt  # This project and its control file are hosted on Windows.
    path = Path(path).resolve()
    if not isinstance(changes, dict) or not changes or CONTROL_FIELDS.intersection(changes):
        raise ValueError('Checkpoint must contain metadata only')
    if not isinstance(expected_sha256, str) or len(expected_sha256) != 64:
        raise ValueError('Current marker SHA256 is required')
    lock_path = path.with_name(path.name + '.writer.lock')
    with lock_path.open('a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        temporary = None
        try:
            before = _read_marker_bytes(path)
            digest = hashlib.sha256(before).hexdigest()
            if digest != expected_sha256:
                raise RuntimeError('Checkpoint source changed; reread current run')
            state = json.loads(before.decode('utf-8-sig'))
            decision = evaluate(state, worker_run_id)
            if not decision['allowed']:
                raise RuntimeError('Checkpoint refused: ' + decision['reason'])
            candidate = state | changes
            payload = (json.dumps(candidate, ensure_ascii=False, indent=2,
                                  allow_nan=False) + '\n').encode('utf-8')
            with tempfile.NamedTemporaryFile(mode='wb', dir=path.parent,
                    prefix=path.name + '.', suffix='.pending', delete=False) as out:
                temporary = Path(out.name)
                out.write(payload)
                out.flush()
                os.fsync(out.fileno())
            if _read_marker_bytes(path) != before:
                raise RuntimeError('Checkpoint source changed before publication')
            # Recheck the real deadline immediately before publication.
            decision = evaluate(state, worker_run_id)
            if not decision['allowed']:
                raise RuntimeError('Checkpoint refused: ' + decision['reason'])
            os.replace(temporary, path)
            temporary = None
            return {'status': 'published', 'before_sha256': digest,
                    'after_sha256': hashlib.sha256(payload).hexdigest(),
                    'control_fields_unchanged': True}
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state',type=Path,default=DEFAULT_STATE)
    parser.add_argument('--run-id',default=CURRENT_RUN)
    parser.add_argument('--callback-run-id')
    args=parser.parse_args()
    decision=check_run(args.state,args.run_id,callback_run_id=args.callback_run_id)
    print(json.dumps(decision))
    raise SystemExit(0 if decision['allowed'] else 2)
