using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using Microsoft.Win32.SafeHandles;

namespace VD.Launcher
{
    internal sealed class ProfileFileInfo
    {
        public long size { get; set; }
        public string modified { get; set; }
    }

    internal sealed class ProfileInfo
    {
        public string name { get; set; }
        public ProfileFileInfo characters { get; set; }
        public ProfileFileInfo events { get; set; }
        public bool usable { get; set; }
        public string detail { get; set; }
    }

    internal static class Profiles
    {
        private const string Characters = "characters.sqlite3";
        private const string Events = "gameplay-events.sqlite3";
        private const string Accounts = "accounts.private.sqlite3";
        private const string Selection = "local-profile.private.json";
        private static readonly string[] Required = { Characters, Events, Accounts, Selection };

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
        private static extern bool CreateDirectoryW(string path, IntPtr security);

        [StructLayout(LayoutKind.Sequential)]
        private struct FileData
        {
            public uint Attributes;
            public System.Runtime.InteropServices.ComTypes.FILETIME Creation, Access, Write;
            public uint Volume, SizeHi, SizeLo, Links, IndexHi, IndexLo;
        }

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool GetFileInformationByHandle(SafeFileHandle file, out FileData data);

        private static void CheckName(string name)
        {
            if (String.IsNullOrWhiteSpace(name) || name != name.Trim() || name.EndsWith(".", StringComparison.Ordinal)
                || name.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0
                || Regex.IsMatch(name, @"^(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[0-9¹²³]|LPT[0-9¹²³]) *(?:\.|$)",
                    RegexOptions.IgnoreCase | RegexOptions.CultureInvariant))
                throw new ArgumentException("请输入有效的单层存档目录名，不能使用路径或系统保留名。");
        }

        private static string Absolute(string path)
        {
            if (String.IsNullOrWhiteSpace(path) || !Regex.IsMatch(path, @"^[a-zA-Z]:[\\/]"))
                throw new ArgumentException("存档位置必须是本机绝对路径。");
            return Path.GetFullPath(path);
        }

        private static string DirectoryPath(string path, bool create)
        {
            string full = Absolute(path);
            string current = Path.GetPathRoot(full);
            foreach (string part in full.Substring(current.Length).Split(new[] { '\\' }, StringSplitOptions.RemoveEmptyEntries))
            {
                current = Path.Combine(current, part);
                if (create && !Directory.Exists(current)) Directory.CreateDirectory(current);
                FileAttributes attributes = File.GetAttributes(current);
                if ((attributes & (FileAttributes.Directory | FileAttributes.ReparsePoint)) != FileAttributes.Directory)
                    throw new IOException("存档路径含链接或非目录项，无法使用。");
            }
            return current;
        }

        private const string CreateScript = @"
from contextlib import closing
from pathlib import Path
import json, sqlite3, sys

dst = Path(sys.argv[1])
characters, events, accounts, config = sys.argv[2:]
for name in (characters, events, accounts):
    with closing(sqlite3.connect(dst / name)) as db:
        if name == accounts:
            db.execute('CREATE TABLE local_users (uid INTEGER PRIMARY KEY AUTOINCREMENT, account TEXT NOT NULL UNIQUE)')
            db.execute('INSERT INTO local_users(account) VALUES (?)', ('local-player',))
            db.commit()
        else:
            db.execute('VACUUM')
        if db.execute('PRAGMA quick_check').fetchone() != ('ok',):
            raise ValueError('SQLite consistency check failed')
profile = {'local_profile': 'local-player', 'slot_version': '', 'slot_region': ''}
(dst / config).write_bytes((json.dumps(profile) + '\n').encode('utf-8'))
";

        internal static void Create(string root, string name, string python)
        {
            CheckName(name);
            if (String.IsNullOrWhiteSpace(python))
                throw new InvalidOperationException("新建存档需要可用的 Python 运行时。");
            string path = Path.Combine(DirectoryPath(root, true), name);
            // CreateDirectoryW fails atomically if any entry already has this name.
            if (!CreateDirectoryW(path, IntPtr.Zero))
            {
                int error = Marshal.GetLastWin32Error();
                if (error == 183 || error == 80) throw new IOException("已存在同名存档或文件。");
                throw new Win32Exception(error);
            }

            try
            {
                var start = new ProcessStartInfo {
                    FileName = python, UseShellExecute = false, CreateNoWindow = true,
                    Arguments = "-B -I -S -c \"" + CreateScript + "\" \"" + path + "\" " + String.Join(" ", Required),
                    RedirectStandardError = true
                };
                using (var process = Process.Start(start))
                {
                    string error = process.StandardError.ReadToEnd();
                    process.WaitForExit();
                    if (process.ExitCode != 0) throw new IOException(error);
                }
                var profile = Inspect(root, name);
                if (!profile.usable) throw new IOException(profile.detail);
            }
            catch (Exception ex)
            {
                try { Directory.Delete(path, true); }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
                throw new IOException("新建存档失败，请检查 Python 环境、目录权限和磁盘空间。", ex);
            }
        }

        private static void CheckFile(FileSystemInfo entry)
        {
            if ((entry.Attributes & FileAttributes.ReparsePoint) != 0)
                throw new IOException("存档中存在链接，无法使用。");
            if ((entry.Attributes & FileAttributes.Directory) != 0) return;
            using (var stream = new FileStream(entry.FullName, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            {
                FileData data;
                if (!GetFileInformationByHandle(stream.SafeFileHandle, out data))
                    throw new Win32Exception(Marshal.GetLastWin32Error());
                if (data.Links != 1) throw new IOException("存档中存在硬链接，无法使用。");
            }
        }

        internal static string Resolve(string root, string name)
        {
            CheckName(name);
            string path = DirectoryPath(Path.Combine(root, name), false);
            foreach (string file in Required)
            {
                string full = Path.Combine(path, file);
                if (File.Exists(full)) CheckFile(new FileInfo(full));
                if (file == Selection) continue;
                foreach (string suffix in new[] { "-wal", "-shm", "-journal" })
                    if (File.Exists(full + suffix)) CheckFile(new FileInfo(full + suffix));
            }
            return path;
        }

        private static ProfileInfo Inspect(string root, string name)
        {
            var profile = new ProfileInfo { name = name };
            string path = Resolve(root, name);
            var missing = new List<string>();
            foreach (string file in Required)
            {
                var info = new FileInfo(Path.Combine(path, file));
                if (!info.Exists || info.Length == 0) missing.Add(file);
                if (!info.Exists || (file != Characters && file != Events)) continue;
                var stat = new ProfileFileInfo {
                    size = info.Length,
                    modified = info.LastWriteTime.ToString("yyyy-MM-dd HH:mm", CultureInfo.InvariantCulture)
                };
                if (file == Characters) profile.characters = stat;
                if (file == Events) profile.events = stat;
            }
            profile.usable = missing.Count == 0;
            profile.detail = profile.usable ? "存档文件齐全" : "暂不可启动，缺失或为空的文件有 " + String.Join("、", missing);
            return profile;
        }

        internal static List<ProfileInfo> List(string root)
        {
            var profiles = new List<ProfileInfo>();
            if (!Directory.Exists(root)) return profiles;
            root = DirectoryPath(root, false);
            foreach (string directory in Directory.EnumerateDirectories(root))
            {
                string name = Path.GetFileName(directory);
                try { profiles.Add(Inspect(root, name)); }
                catch (Exception ex)
                {
                    if (!(ex is IOException || ex is ArgumentException || ex is Win32Exception || ex is UnauthorizedAccessException)) throw;
                    profiles.Add(new ProfileInfo { name = name, detail = ex.Message });
                }
            }
            profiles.Sort((a, b) => StringComparer.OrdinalIgnoreCase.Compare(a.name, b.name));
            return profiles;
        }

        // The launcher requires an idle host. Never let SQLite create WAL/SHM files in the source.
        // For pending transactions, open a private copy with its journal so committed WAL pages survive.
        private const string BackupScript = @"
from contextlib import closing
from pathlib import Path
import shutil, sqlite3, sys, tempfile

src, dst = map(Path, sys.argv[1:3])
databases, config = sys.argv[3:-1], sys.argv[-1]
def inputs():
    for name in databases:
        for suffix in ('', '-wal', '-journal'):
            file = src / (name + suffix)
            if file.exists():
                st = file.stat()
                yield file, (st.st_ino, st.st_size, st.st_mtime_ns)
    yield src / config, (src / config).read_bytes()

before = dict(inputs())
with tempfile.TemporaryDirectory(dir=dst.parent, prefix='.partial-') as temporary:
    work = Path(temporary)
    result = work / 'snapshot'
    result.mkdir()
    for name in databases:
        source = src / name
        sidecars = [src / (name + suffix) for suffix in ('-wal', '-journal') if (src / (name + suffix)) in before]
        if sidecars:
            source = Path(shutil.copyfile(source, work / name))
            for sidecar in sidecars:
                shutil.copyfile(sidecar, work / sidecar.name)
        uri = source.as_uri() + ('?mode=ro' if sidecars else '?mode=ro&immutable=1')
        with closing(sqlite3.connect(uri, uri=True)) as reader, closing(sqlite3.connect(result / name)) as writer:
            reader.backup(writer)
            if writer.execute('PRAGMA quick_check').fetchone() != ('ok',):
                raise ValueError('SQLite consistency check failed')
    (result / config).write_bytes(before[src / config])
    if before != dict(inputs()):
        raise ValueError('The profile changed during backup')
    result.rename(dst)
";

        internal static string Backup(string root, string name, string backupRoot, string python)
        {
            var profile = Inspect(root, name);
            if (!profile.usable) throw new InvalidOperationException(profile.detail);
            string source = Path.Combine(Path.GetFullPath(root), name);
            string target = Absolute(backupRoot);
            if ((target.TrimEnd('\\') + "\\").StartsWith(source + "\\", StringComparison.OrdinalIgnoreCase))
                throw new IOException("备份位置不能位于当前存档内。");
            target = DirectoryPath(target, true);
            string destination = Path.Combine(target, name + "-" + DateTime.Now.ToString("yyyyMMdd-HHmmss-ffffff", CultureInfo.InvariantCulture));
            var start = new ProcessStartInfo {
                FileName = python, UseShellExecute = false, CreateNoWindow = true,
                Arguments = "-B -I -S -c \"" + BackupScript + "\" \"" + source + "\" \"" + destination + "\" " + String.Join(" ", Required),
                RedirectStandardError = true
            };
            using (var process = Process.Start(start))
            {
                string error = process.StandardError.ReadToEnd();
                process.WaitForExit();
                if (process.ExitCode != 0 || !Directory.Exists(destination))
                {
                    if (error.Contains("The profile changed during backup"))
                        throw new IOException("备份期间存档发生变化，已取消本次备份。");
                    if (error.Contains("sqlite3.DatabaseError") || error.Contains("SQLite consistency check failed"))
                        throw new IOException("数据库未通过一致性检查，已取消本次备份。");
                    throw new IOException("备份未完成，请检查文件占用、Python 环境和磁盘空间。");
                }
            }
            return destination;
        }
    }
}
