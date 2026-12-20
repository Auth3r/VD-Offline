"""Zero-WinDbg Windows x64 in-memory startup patcher for VD-Offline.

Replaces cdb.exe + scripts/cdb-resumed-local-probe.txt using Python ctypes
and the Win32 Debug API. Does NOT modify Vindictus.exe on disk.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from pathlib import Path
from typing import Callable, Iterable

# Two startup branch patches (equivalent to lines 2-3 of cdb-resumed-local-probe.txt):
#   1) bp Vindictus+0x56a2267 -> rip = Vindictus+0x56a2278
#   2) bp Vindictus+0x5692086 -> eax = 1
PATCH_SKIP_RVA = 0x56A2267
PATCH_SKIP_TARGET_RVA = 0x56A2278
PATCH_OWNED_RVA = 0x5692086

DEBUG_ONLY_THIS_PROCESS = 0x00000002
INFINITE = 0xFFFFFFFF

EXCEPTION_DEBUG_EVENT = 1
CREATE_THREAD_DEBUG_EVENT = 2
CREATE_PROCESS_DEBUG_EVENT = 3
EXIT_THREAD_DEBUG_EVENT = 4
EXIT_PROCESS_DEBUG_EVENT = 5
LOAD_DLL_DEBUG_EVENT = 6

EXCEPTION_BREAKPOINT = 0x80000003
EXCEPTION_SINGLE_STEP = 0x80000004

DBG_CONTINUE = 0x00010002
DBG_EXCEPTION_NOT_HANDLED = 0x80010001

CONTEXT_AMD64 = 0x00100000
CONTEXT_CONTROL = CONTEXT_AMD64 | 0x00000001
CONTEXT_INTEGER = CONTEXT_AMD64 | 0x00000002
CONTEXT_SIZE = 1232
CTX_FLAGS_OFF = 0x30
CTX_EFLAGS_OFF = 0x44
CTX_RAX_OFF = 0x78
CTX_RIP_OFF = 0xF8
TRAP_FLAG = 0x100

THREAD_ALL_ACCESS = 0x001FFFFF
DEBUG_EVENT_SIZE = 176
EVENT_UNION_OFF = 16


class STARTUPINFOW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD),
        ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.POINTER(wintypes.BYTE)),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE),
        ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD),
        ("dwThreadId", wintypes.DWORD),
    ]


def _setup_kernel32():
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateProcessW.argtypes = [
        wintypes.LPCWSTR, wintypes.LPWSTR,
        ctypes.c_void_p, ctypes.c_void_p,
        wintypes.BOOL, wintypes.DWORD,
        ctypes.c_void_p, wintypes.LPCWSTR,
        ctypes.POINTER(STARTUPINFOW),
        ctypes.POINTER(PROCESS_INFORMATION),
    ]
    k32.CreateProcessW.restype = wintypes.BOOL

    k32.WaitForDebugEvent.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    k32.WaitForDebugEvent.restype = wintypes.BOOL

    k32.ContinueDebugEvent.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.DWORD]
    k32.ContinueDebugEvent.restype = wintypes.BOOL

    k32.ReadProcessMemory.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t),
    ]
    k32.ReadProcessMemory.restype = wintypes.BOOL

    k32.WriteProcessMemory.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t),
    ]
    k32.WriteProcessMemory.restype = wintypes.BOOL

    k32.FlushInstructionCache.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t]
    k32.FlushInstructionCache.restype = wintypes.BOOL

    k32.OpenThread.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.OpenThread.restype = wintypes.HANDLE

    k32.GetThreadContext.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    k32.GetThreadContext.restype = wintypes.BOOL

    k32.SetThreadContext.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    k32.SetThreadContext.restype = wintypes.BOOL

    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.CloseHandle.restype = wintypes.BOOL
    return k32


def _u32(buf: bytes, off: int) -> int:
    return int.from_bytes(buf[off:off + 4], "little")


def _u64(buf: bytes, off: int) -> int:
    return int.from_bytes(buf[off:off + 8], "little")


def _set_u32(buf: ctypes.Array, off: int, val: int) -> None:
    ctypes.memmove(ctypes.addressof(buf) + off, (val & 0xFFFFFFFF).to_bytes(4, "little"), 4)


def _set_u64(buf: ctypes.Array, off: int, val: int) -> None:
    ctypes.memmove(ctypes.addressof(buf) + off, (val & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little"), 8)


def _aligned_context() -> tuple[ctypes.Array, int]:
    raw = ctypes.create_string_buffer(CONTEXT_SIZE + 16)
    addr = ctypes.addressof(raw)
    aligned = (addr + 15) & ~15
    return raw, aligned


def _read_byte(k32, h_proc, addr: int) -> int | None:
    out = (ctypes.c_ubyte * 1)()
    n = ctypes.c_size_t(0)
    if not k32.ReadProcessMemory(h_proc, ctypes.c_void_p(addr), out, 1, ctypes.byref(n)) or n.value != 1:
        return None
    return int(out[0])


def _write_byte(k32, h_proc, addr: int, b: int) -> bool:
    inp = (ctypes.c_ubyte * 1)(b & 0xFF)
    n = ctypes.c_size_t(0)
    ok = bool(k32.WriteProcessMemory(h_proc, ctypes.c_void_p(addr), inp, 1, ctypes.byref(n)) and n.value == 1)
    if ok:
        k32.FlushInstructionCache(h_proc, ctypes.c_void_p(addr), 1)
    return ok


def _quote_arg(arg: str) -> str:
    if not arg or any(c in arg for c in ' \t"'):
        return '"' + arg.replace('"', '\\"') + '"'
    return arg


def launch_game_with_patches(
    game_exe: Path,
    args: Iterable[str] = ("-nosteam", "-textconfig"),
    cwd: Path | None = None,
    log_fn: Callable[[str], None] | None = None,
) -> int:
    """Launch Vindictus.exe under minimal ctypes debug loop with startup patches."""
    def _log(msg: str) -> None:
        if log_fn is not None:
            log_fn(msg)

    k32 = _setup_kernel32()
    cmdline_str = " ".join([_quote_arg(str(game_exe))] + [_quote_arg(a) for a in args])
    cmdline = ctypes.create_unicode_buffer(cmdline_str)

    si = STARTUPINFOW()
    si.cb = ctypes.sizeof(STARTUPINFOW)
    pi = PROCESS_INFORMATION()

    ok = k32.CreateProcessW(
        str(game_exe),
        cmdline,
        None,
        None,
        False,
        DEBUG_ONLY_THIS_PROCESS,
        None,
        str(cwd or game_exe.parent),
        ctypes.byref(si),
        ctypes.byref(pi),
    )
    if not ok:
        err = ctypes.get_last_error()
        raise RuntimeError(f"CreateProcessW failed (error={err}): {game_exe}")

    _log(f"win_launcher started pid={pi.dwProcessId} (zero-WinDbg mode)")

    h_proc = pi.hProcess
    image_base = 0
    bp_orig: dict[int, int] = {}
    bp_kinds: dict[int, str] = {}
    rearm_by_tid: dict[int, int] = {}
    hits = {"skip": 0, "owned": 0}
    seen_initial_bp = False
    ev_buf = ctypes.create_string_buffer(DEBUG_EVENT_SIZE)
    ctx_raw, ctx_ptr = _aligned_context()
    exit_code = 0

    def try_install_bps() -> None:
        if not image_base:
            return
        targets = (
            (image_base + PATCH_SKIP_RVA, "skip"),
            (image_base + PATCH_OWNED_RVA, "owned"),
        )
        for addr, kind in targets:
            if addr in bp_orig:
                continue
            orig = _read_byte(k32, h_proc, addr)
            if orig is None or orig == 0xCC:
                continue
            if _write_byte(k32, h_proc, addr, 0xCC):
                bp_orig[addr] = orig
                bp_kinds[addr] = kind
                _log(f"bp armed: {kind} at {hex(addr)} (orig={hex(orig)})")

    try:
        while True:
            if not k32.WaitForDebugEvent(ev_buf, INFINITE):
                err = ctypes.get_last_error()
                _log(f"WaitForDebugEvent ended (error={err})")
                break

            raw = ev_buf.raw
            code = _u32(raw, 0)
            pid = _u32(raw, 4)
            tid = _u32(raw, 8)
            cont_status = DBG_CONTINUE

            if code == CREATE_PROCESS_DEBUG_EVENT:
                h_file = _u64(raw, EVENT_UNION_OFF + 0)
                image_base = _u64(raw, EVENT_UNION_OFF + 24)
                if h_file:
                    k32.CloseHandle(wintypes.HANDLE(h_file))
                _log(f"image_base={hex(image_base)}")
                try_install_bps()

            elif code == LOAD_DLL_DEBUG_EVENT:
                h_file = _u64(raw, EVENT_UNION_OFF + 0)
                if h_file:
                    k32.CloseHandle(wintypes.HANDLE(h_file))
                if len(bp_orig) < 2:
                    try_install_bps()

            elif code == EXIT_PROCESS_DEBUG_EVENT:
                exit_code = _u32(raw, EVENT_UNION_OFF + 0)
                k32.ContinueDebugEvent(pid, tid, DBG_CONTINUE)
                break

            elif code == EXCEPTION_DEBUG_EVENT:
                exc_code = _u32(raw, EVENT_UNION_OFF + 0)
                exc_addr = _u64(raw, EVENT_UNION_OFF + 16)
                first_chance = _u32(raw, EVENT_UNION_OFF + 152)

                if exc_code == EXCEPTION_BREAKPOINT:
                    if not seen_initial_bp:
                        seen_initial_bp = True
                        if len(bp_orig) < 2:
                            try_install_bps()
                        cont_status = DBG_CONTINUE
                    elif exc_addr in bp_orig:
                        kind = bp_kinds[exc_addr]
                        h_thr = k32.OpenThread(THREAD_ALL_ACCESS, False, tid)
                        if h_thr:
                            try:
                                ctypes.memset(ctx_ptr, 0, CONTEXT_SIZE)
                                ctypes.memmove(ctx_ptr + CTX_FLAGS_OFF, (CONTEXT_CONTROL | CONTEXT_INTEGER).to_bytes(4, "little"), 4)
                                if k32.GetThreadContext(h_thr, ctypes.c_void_p(ctx_ptr)):
                                    ctx_bytes = ctypes.string_at(ctx_ptr, CONTEXT_SIZE)
                                    if kind == "skip":
                                        new_rip = image_base + PATCH_SKIP_TARGET_RVA
                                        ctypes.memmove(ctx_ptr + CTX_RIP_OFF, new_rip.to_bytes(8, "little"), 8)
                                        hits["skip"] += 1
                                        if hits["skip"] <= 3:
                                            _log(f"patch hit: skip (#{hits['skip']}) -> rip={hex(new_rip)}")
                                    else:
                                        # Rewind RIP to original instruction, set EAX=1, single-step to re-arm
                                        _write_byte(k32, h_proc, exc_addr, bp_orig[exc_addr])
                                        ctypes.memmove(ctx_ptr + CTX_RIP_OFF, exc_addr.to_bytes(8, "little"), 8)
                                        rax = _u64(ctx_bytes, CTX_RAX_OFF)
                                        new_rax = (rax & ~0xFFFFFFFF) | 1
                                        ctypes.memmove(ctx_ptr + CTX_RAX_OFF, new_rax.to_bytes(8, "little"), 8)
                                        eflags = _u32(ctx_bytes, CTX_EFLAGS_OFF) | TRAP_FLAG
                                        ctypes.memmove(ctx_ptr + CTX_EFLAGS_OFF, eflags.to_bytes(4, "little"), 4)
                                        rearm_by_tid[tid] = exc_addr
                                        hits["owned"] += 1
                                        if hits["owned"] <= 3:
                                            _log(f"patch hit: owned (#{hits['owned']}) eax=1")
                                    k32.SetThreadContext(h_thr, ctypes.c_void_p(ctx_ptr))
                            finally:
                                k32.CloseHandle(h_thr)
                        cont_status = DBG_CONTINUE
                    else:
                        cont_status = DBG_EXCEPTION_NOT_HANDLED

                elif exc_code == EXCEPTION_SINGLE_STEP:
                    rearm_addr = rearm_by_tid.pop(tid, None)
                    if rearm_addr is not None:
                        _write_byte(k32, h_proc, rearm_addr, 0xCC)
                        cont_status = DBG_CONTINUE
                    else:
                        cont_status = DBG_EXCEPTION_NOT_HANDLED
                else:
                    if not first_chance or exc_code == 0xC0000005:
                        rva = hex(exc_addr - image_base) if image_base and exc_addr >= image_base else hex(exc_addr)
                        _log(f"exception code={hex(exc_code)} first={first_chance} addr={hex(exc_addr)} rva={rva}")
                    cont_status = DBG_EXCEPTION_NOT_HANDLED

            k32.ContinueDebugEvent(pid, tid, cont_status)
    finally:
        k32.CloseHandle(pi.hThread)
        k32.CloseHandle(pi.hProcess)

    _log(f"win_launcher exited (rc={exit_code}, hits={hits})")
    return int(exit_code)
