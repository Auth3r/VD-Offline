using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

namespace VdLauncher.Native
{
    public sealed class GamePatchRunner
    {
        public sealed class Patch
        {
            internal readonly uint Rva, Value;
            internal readonly bool Jump, Persistent;

            private Patch(uint rva, uint value, bool jump, bool persistent)
            {
                Rva = rva;
                Value = value;
                Jump = jump;
                Persistent = persistent;
            }

            public static Patch SetRip(uint rva, uint targetRva, bool persistent = true)
            {
                return new Patch(rva, targetRva, true, persistent);
            }

            public static Patch SetEax(uint rva, uint value, bool persistent = true)
            {
                return new Patch(rva, value, false, persistent);
            }
        }

        public static int Run(string exe, string args = null, string cwd = null,
            IEnumerable<Patch> patches = null, Action<string> log = null,
            CancellationToken cancellation = default(CancellationToken))
        {
            if (IntPtr.Size != 8) throw new PlatformNotSupportedException("Use the x64 runner.");
            cancellation.ThrowIfCancellationRequested();
            exe = Path.GetFullPath(exe);
            var runner = new GamePatchRunner(log);
            return runner.Launch(exe, args, Path.GetFullPath(cwd ?? Path.GetDirectoryName(exe)),
                patches ?? new[] { Patch.SetRip(0x56a2267, 0x56a2278), Patch.SetEax(0x5692086, 1) },
                cancellation);
        }

        private sealed class Site
        {
            internal Patch Patch;
            internal long Address;
            internal byte Original;
        }

        private const uint ExceptionEvent = 1, CreateThread = 2, CreateProcess = 3,
            ExitThread = 4, ExitProcess = 5, LoadDll = 6;
        private const uint Breakpoint = 0x80000003, SingleStep = 0x80000004,
            Handled = 0x10002, Pass = 0x80010001, DebugOnlyThisProcess = 2;
        private const byte Int3 = 0xcc;
        private readonly Dictionary<long, Site> sites = new Dictionary<long, Site>();
        private readonly Dictionary<uint, IntPtr> threads = new Dictionary<uint, IntPtr>();
        private readonly Action<string> log;
        private ProcessInfo child;
        private IntPtr context;
        private long image;
        private bool loaderSeen;
        private Site stepping;
        private uint stepThread;
        private bool hadTrapFlag;

        private GamePatchRunner(Action<string> log) { this.log = log; }

        private void Log(string message)
        {
            if (log != null) try { log(message); } catch (Exception) { /* The observer cannot stop the child. */ }
        }

        private static void Check(bool ok, string operation)
        {
            if (ok) return;
            int error = Marshal.GetLastWin32Error();
            throw new Win32Exception(error, operation + ": " + new Win32Exception(error).Message);
        }

        private int Launch(string exe, string args, string cwd, IEnumerable<Patch> patches,
            CancellationToken cancellation)
        {
            var startup = new StartupInfo { Size = Marshal.SizeOf(typeof(StartupInfo)) };
            var command = new StringBuilder("\"" + exe + "\" " + args);
            IntPtr storage = Marshal.AllocHGlobal(1232 + 15);
            context = new IntPtr((storage.ToInt64() + 15) & ~15L);
            bool attached = false;
            try
            {
                Check(CreateProcessW(exe, command, IntPtr.Zero, IntPtr.Zero, false,
                    DebugOnlyThisProcess, IntPtr.Zero, cwd, ref startup, out child), "CreateProcessW");
                attached = true;
                Check(DebugSetProcessKillOnExit(true), "DebugSetProcessKillOnExit");
                while (true)
                {
                    cancellation.ThrowIfCancellationRequested();
                    DebugEvent ev;
                    if (!WaitForDebugEvent(out ev, 100))
                    {
                        if (Marshal.GetLastWin32Error() == 121) continue; // ERROR_SEM_TIMEOUT
                        Check(false, "WaitForDebugEvent");
                    }
                    uint status = Handled;
                    switch (ev.Kind)
                    {
                        case CreateProcess:
                            CloseFile(ev.Handle);
                            image = ev.ImageBase.ToInt64();
                            threads.Add(ev.Tid, ev.InitialThread);
                            Install(patches);
                            Log("Image base=0x" + image.ToString("X"));
                            break;
                        case LoadDll:
                            CloseFile(ev.Handle);
                            break;
                        case CreateThread:
                            threads.Add(ev.Tid, ev.Handle);
                            if (stepping != null) Suspend(ev.Handle);
                            break;
                        case ExitThread:
                            threads.Remove(ev.Tid);
                            if (stepping != null && stepThread == ev.Tid) Rearm();
                            break;
                        case ExceptionEvent:
                            status = OnException(ev);
                            break;
                    }
                    Check(ContinueDebugEvent(ev.Pid, ev.Tid, status), "ContinueDebugEvent");
                    if (ev.Kind == ExitProcess)
                    {
                        attached = false;
                        return unchecked((int)ev.Code);
                    }
                }
            }
            finally
            {
                try { if (attached) StopChild(); }
                finally
                {
                    CloseFile(child.Thread);
                    CloseFile(child.Process);
                    Marshal.FreeHGlobal(storage);
                }
            }
        }

        // A stopped runner must never leave its child executing with INT3 or TF set.
        private void StopChild()
        {
            if (!TerminateProcess(child.Process, 1223))
            {
                int error = Marshal.GetLastWin32Error();
                if (WaitForSingleObject(child.Process, 0) != 0)
                    throw new Win32Exception(error, "Could not stop the debuggee.");
            }
            if (!DebugActiveProcessStop(child.Pid))
                Log("DebugActiveProcessStop returned error " + Marshal.GetLastWin32Error());
            uint wait = WaitForSingleObject(child.Process, 5000);
            if (wait == 258) throw new TimeoutException("Child did not exit after termination.");
            Check(wait == 0, "WaitForSingleObject");
        }

        private static void CloseFile(IntPtr handle)
        {
            if (handle != IntPtr.Zero && handle != new IntPtr(-1)) CloseHandle(handle);
        }

        private byte[] Read(long address, int count)
        {
            byte[] data = new byte[count];
            UIntPtr read;
            Check(ReadProcessMemory(child.Process, new IntPtr(address), data, (UIntPtr)count, out read),
                "ReadProcessMemory");
            if (read.ToUInt64() != (ulong)count) throw new IOException("Short image read.");
            return data;
        }

        private void Write(Site site, byte value)
        {
            var address = new IntPtr(site.Address);
            UIntPtr written;
            Check(WriteProcessMemory(child.Process, address, new[] { value }, (UIntPtr)1, out written),
                "WriteProcessMemory");
            if (written.ToUInt64() != 1) throw new IOException("Short breakpoint write.");
            Check(FlushInstructionCache(child.Process, address, (UIntPtr)1), "FlushInstructionCache");
        }

        private void Install(IEnumerable<Patch> patches)
        {
            var dos = Read(image, 64);
            var pe = Read(image + BitConverter.ToUInt32(dos, 60), 84);
            if (BitConverter.ToUInt32(pe, 0) != 0x4550 || BitConverter.ToUInt16(pe, 4) != 0x8664 ||
                BitConverter.ToUInt16(pe, 24) != 0x20b)
                throw new BadImageFormatException("Expected an AMD64 PE32+ executable.");
            uint size = BitConverter.ToUInt32(pe, 80);
            foreach (var patch in patches)
            {
                if (patch.Rva >= size || (patch.Jump && (patch.Value >= size || patch.Rva == patch.Value)))
                    throw new ArgumentException("Invalid patch RVA 0x" + patch.Rva.ToString("X"));
                long address = image + patch.Rva;
                byte original = Read(address, 1)[0];
                if (original == Int3) throw new InvalidOperationException("Existing INT3 at patch site.");
                sites.Add(address, new Site { Address = address, Patch = patch, Original = original });
            }
            foreach (var site in sites.Values) Write(site, Int3);
        }

        private static void Suspend(IntPtr thread)
        {
            Check(SuspendThread(thread) != uint.MaxValue, "SuspendThread");
        }

        private void Rearm()
        {
            Write(stepping, Int3);
            foreach (var thread in threads)
                if (thread.Key != stepThread)
                    Check(ResumeThread(thread.Value) != uint.MaxValue, "ResumeThread");
            stepping = null;
            Log("Rearmed INT3");
        }

        // Offsets in the 16-byte aligned AMD64 CONTEXT from winnt.h.
        private const int Flags = 48, EFlags = 68, Dr6 = 104, Rax = 120, Rip = 248, TF = 0x100;
        private const int ControlInteger = 0x100003, DebugRegisters = 0x10;

        private void GetContext(uint tid)
        {
            Marshal.WriteInt32(context, Flags, ControlInteger | DebugRegisters);
            Check(GetThreadContext(threads[tid], context), "GetThreadContext");
        }

        private void SetContext(uint tid)
        {
            Marshal.WriteInt32(context, Flags, ControlInteger);
            Check(SetThreadContext(threads[tid], context), "SetThreadContext");
        }

        private uint OnException(DebugEvent ev)
        {
            if (ev.FirstChance == 0) return Pass;
            if (stepping != null && stepThread == ev.Tid)
            {
                GetContext(ev.Tid);
                long cause = Marshal.ReadInt64(context, Dr6);
                // Windows can report DR6=0 when there are no hardware breakpoints.
                bool ours = ev.Code == SingleStep && !hadTrapFlag && stepping.Original != 0xf1 &&
                    (cause == 0 || ((cause & 0x4000) != 0 && (cause & 0xa00f) == 0));
                if (!hadTrapFlag)
                {
                    Marshal.WriteInt32(context, EFlags, Marshal.ReadInt32(context, EFlags) & ~TF);
                    SetContext(ev.Tid);
                }
                // An instruction fault must also release the other threads.
                Rearm();
                return ours ? Handled : Pass;
            }
            if (ev.Code != Breakpoint) return Pass;

            Site site;
            if (!sites.TryGetValue(ev.ExceptionAddress.ToInt64(), out site))
            {
                if (loaderSeen || ev.Tid != child.Tid) return Pass;
                var name = new StringBuilder(1024);
                if (GetMappedFileNameW(child.Process, ev.ExceptionAddress, name, name.Capacity) == 0 ||
                    !name.ToString().EndsWith(@"\System32\ntdll.dll", StringComparison.OrdinalIgnoreCase))
                    return Pass;
                loaderSeen = true;
                Log("Initial loader breakpoint");
                return Handled;
            }

            GetContext(ev.Tid);
            var patch = site.Patch;
            if (stepping != null)
            {
                // A peer already trapped before SuspendThread. Retry after rearming.
                Marshal.WriteInt64(context, Rip, site.Address);
                SetContext(ev.Tid);
                return Handled;
            }
            if (!patch.Persistent)
            {
                Write(site, site.Original);
                sites.Remove(site.Address);
            }
            Marshal.WriteInt64(context, Rip, patch.Jump ? image + patch.Value : site.Address);
            if (!patch.Jump)
            {
                Marshal.WriteInt64(context, Rax, patch.Value); // EAX writes zero-extend on x64.
                if (patch.Persistent)
                {
                    foreach (var peer in threads)
                        if (peer.Key != ev.Tid) Suspend(peer.Value);
                    Write(site, site.Original);
                    stepping = site;
                    stepThread = ev.Tid;
                    int flags = Marshal.ReadInt32(context, EFlags);
                    hadTrapFlag = (flags & TF) != 0;
                    Marshal.WriteInt32(context, EFlags, flags | TF);
                }
            }
            SetContext(ev.Tid);
            Log(string.Format("RVA 0x{0:X} {1}=0x{2:X}", patch.Rva,
                patch.Jump ? "SetRip RVA" : "SetEax", patch.Value));
            return Handled;
        }

        [StructLayout(LayoutKind.Sequential, Size = 104)]
        private struct StartupInfo { public int Size; }

        [StructLayout(LayoutKind.Sequential)]
        private struct ProcessInfo
        {
            public IntPtr Process, Thread;
            public uint Pid, Tid;
        }

        // DEBUG_EVENT.u begins at byte 16 on x64. Event process/thread handles
        // belong to the debugger API and close on ContinueDebugEvent for exit.
        [StructLayout(LayoutKind.Explicit, Size = 176)]
        private struct DebugEvent
        {
            [FieldOffset(0)] public uint Kind;
            [FieldOffset(4)] public uint Pid;
            [FieldOffset(8)] public uint Tid;
            [FieldOffset(16)] public IntPtr Handle;
            [FieldOffset(16)] public uint Code;
            [FieldOffset(32)] public IntPtr InitialThread;
            [FieldOffset(32)] public IntPtr ExceptionAddress;
            [FieldOffset(40)] public IntPtr ImageBase;
            [FieldOffset(168)] public uint FirstChance;
        }

        private const string K = "kernel32.dll";
        [DllImport(K, CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
        private static extern bool CreateProcessW(string exe, StringBuilder args, IntPtr pa, IntPtr ta,
            bool inherit, uint flags, IntPtr env, string cwd, ref StartupInfo startup, out ProcessInfo info);
        [DllImport(K, SetLastError = true)]
        private static extern bool WaitForDebugEvent(out DebugEvent ev, uint ms);
        [DllImport(K, SetLastError = true)]
        private static extern bool ContinueDebugEvent(uint pid, uint tid, uint status);
        [DllImport(K, SetLastError = true)]
        private static extern bool DebugActiveProcessStop(uint pid);
        [DllImport(K, SetLastError = true)]
        private static extern bool DebugSetProcessKillOnExit(bool kill);
        [DllImport(K, SetLastError = true)]
        private static extern bool GetThreadContext(IntPtr thread, IntPtr ctx);
        [DllImport(K, SetLastError = true)]
        private static extern bool SetThreadContext(IntPtr thread, IntPtr ctx);
        [DllImport(K, SetLastError = true)]
        private static extern uint SuspendThread(IntPtr thread);
        [DllImport(K, SetLastError = true)]
        private static extern uint ResumeThread(IntPtr thread);
        [DllImport(K, SetLastError = true)]
        private static extern bool ReadProcessMemory(IntPtr process, IntPtr address, [Out] byte[] bytes,
            UIntPtr length, out UIntPtr read);
        [DllImport(K, SetLastError = true)]
        private static extern bool WriteProcessMemory(IntPtr process, IntPtr address, byte[] bytes,
            UIntPtr length, out UIntPtr written);
        [DllImport(K, SetLastError = true)]
        private static extern bool FlushInstructionCache(IntPtr process, IntPtr address, UIntPtr length);
        [DllImport("psapi.dll", CharSet = CharSet.Unicode, ExactSpelling = true)]
        private static extern uint GetMappedFileNameW(IntPtr process, IntPtr address, StringBuilder name, int size);
        [DllImport(K, SetLastError = true)]
        private static extern bool TerminateProcess(IntPtr process, uint exitCode);
        [DllImport(K, SetLastError = true)]
        private static extern uint WaitForSingleObject(IntPtr handle, uint ms);
        [DllImport(K)]
        private static extern bool CloseHandle(IntPtr handle);
    }
}
