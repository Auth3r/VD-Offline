using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;

namespace VD.Launcher
{
    internal sealed class DisplaySettings
    {
        public int width { get; set; }
        public int height { get; set; }
        public int mode { get; set; }
        public string language { get; set; }

        public DisplaySettings()
        {
            width = 1600;
            height = 900;
            mode = 2;
            language = "zh-Hans";
        }
    }

    internal static class GameIni
    {
        private const string Release = "/Script/Vindictus.VinReleaseEnvironment";
        private const string Endpoint = "EndPointJsonUrl";
        private const string LocalUrl = "http://127.0.0.1:27080/endpoints.json";
        private const string Display = "/Script/Vindictus.VinSettingLocal";
        private const string Intl = "Internationalization";
        private static readonly Regex Language = new Regex(@"\A[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*\z");

        internal static bool IsLocal(string file)
        {
            if (!File.Exists(file)) return false;
            var doc = new IniFile(File.ReadAllBytes(file));
            return PointsToLocal(doc);
        }

        private static bool PointsToLocal(IniFile doc)
        {
            var urls = doc.Values(Release, Endpoint);
            return urls.Count > 0 && urls.TrueForAll(value => value == LocalUrl);
        }

        internal static void Patch(string file)
        {
            bool exists = File.Exists(file);
            byte[] original = exists ? File.ReadAllBytes(file) : new byte[0];
            var doc = new IniFile(original);
            if (PointsToLocal(doc)) return;
            doc.Set(Release, Endpoint, "\"" + LocalUrl + "\"");
            string backup = file + ".vd_backup";
            if (exists && !File.Exists(backup)) WriteAtomic(backup, original, false);
            WriteAtomic(file, doc.Bytes(), exists);
        }

        internal static void Restore(string file)
        {
            byte[] original = File.ReadAllBytes(file + ".vd_backup");
            WriteAtomic(file, original, File.Exists(file));
        }

        private static int Number(string value, int min, int max, int fallback)
        {
            int result;
            return int.TryParse(value, NumberStyles.None, CultureInfo.InvariantCulture, out result)
                && result >= min && result <= max ? result : fallback;
        }

        private static bool ValidLanguage(string value)
        {
            return value != null && value.Length <= 63 && Language.IsMatch(value);
        }

        internal static DisplaySettings ReadDisplay(string file)
        {
            var settings = new DisplaySettings();
            if (!File.Exists(file)) return settings;
            var doc = new IniFile(File.ReadAllBytes(file));
            settings.width = Number(doc.Get(Display, "ResolutionSizeX"), 640, 16384, settings.width);
            settings.height = Number(doc.Get(Display, "ResolutionSizeY"), 360, 16384, settings.height);
            settings.mode = Number(doc.Get(Display, "FullscreenMode"), 0, 2, settings.mode);
            string language = doc.Get(Intl, "Language");
            if (ValidLanguage(language)) settings.language = language;
            return settings;
        }

        internal static void SaveDisplay(string file, DisplaySettings settings)
        {
            if (settings == null) throw new ArgumentNullException("settings");
            if (settings.width < 640 || settings.width > 16384) throw new ArgumentOutOfRangeException("width");
            if (settings.height < 360 || settings.height > 16384) throw new ArgumentOutOfRangeException("height");
            if (settings.mode < 0 || settings.mode > 2) throw new ArgumentOutOfRangeException("mode");
            if (!ValidLanguage(settings.language)) throw new ArgumentException("Invalid language tag.", "language");

            bool exists = File.Exists(file);
            var doc = new IniFile(exists ? File.ReadAllBytes(file) : new byte[0]);
            string x = settings.width.ToString(CultureInfo.InvariantCulture);
            string y = settings.height.ToString(CultureInfo.InvariantCulture);
            string mode = settings.mode.ToString(CultureInfo.InvariantCulture);
            if (doc.Get(Display, "Version") == null) doc.Set(Display, "Version", "5");
            doc.Set(Display, "ResolutionSizeX", x);
            doc.Set(Display, "ResolutionSizeY", y);
            doc.Set(Display, "LastUserConfirmedResolutionSizeX", x);
            doc.Set(Display, "LastUserConfirmedResolutionSizeY", y);
            doc.Set(Display, "FullscreenMode", mode);
            doc.Set(Display, "LastConfirmedFullscreenMode", mode);
            if (doc.Get(Display, "PreferredFullscreenMode") == null) doc.Set(Display, "PreferredFullscreenMode", "1");
            doc.Set(Intl, "Language", settings.language);
            doc.Set(Intl, "Locale", settings.language);
            WriteAtomic(file, doc.Bytes(), exists);
        }

        private static void WriteAtomic(string file, byte[] data, bool replace)
        {
            file = Path.GetFullPath(file);
            Directory.CreateDirectory(Path.GetDirectoryName(file));
            string temp = file + "." + Guid.NewGuid().ToString("N") + ".tmp";
            try
            {
                using (var stream = new FileStream(temp, FileMode.CreateNew, FileAccess.Write, FileShare.None))
                {
                    stream.Write(data, 0, data.Length);
                    stream.Flush(true);
                }
                if (replace) File.Replace(temp, file, null);
                else File.Move(temp, file);
            }
            finally { if (File.Exists(temp)) File.Delete(temp); }
        }

        private sealed class IniFile
        {
            private static readonly Regex Header = new Regex(@"^[ \t]*\[([^\]]+)\][ \t]*(?:[;#].*)?$");
            private static readonly Regex Field = new Regex(@"^[ \t]*([^;#=\s]+)[ \t]*=[ \t]*(""[^""]*""|[^;#]*?)[ \t]*(?:[;#].*)?$");
            private readonly Encoding encoding;
            private readonly string newline;
            private readonly List<string> lines;
            private readonly bool finalNewline;

            internal IniFile(byte[] bytes)
            {
                // All edited values are ASCII. A byte-for-byte mapping for unmarked files
                // preserves UTF-8 and legacy code pages without guessing the system locale.
                encoding = Encoding.GetEncoding(28591);
                foreach (Encoding candidate in new Encoding[] {
                    new UTF32Encoding(false, true, true), new UTF32Encoding(true, true, true),
                    new UnicodeEncoding(false, true, true), new UnicodeEncoding(true, true, true),
                    new UTF8Encoding(true, true) })
                {
                    byte[] mark = candidate.GetPreamble();
                    if (bytes.Length < mark.Length) continue;
                    int i = 0;
                    while (i < mark.Length && bytes[i] == mark[i]) i++;
                    if (i == mark.Length) { encoding = candidate; break; }
                }
                int offset = encoding.GetPreamble().Length;
                string text = encoding.GetString(bytes, offset, bytes.Length - offset);
                Match first = Regex.Match(text, @"\r\n?|\n");
                newline = first.Success ? first.Value : "\r\n";
                finalNewline = text.Length == 0 || text.EndsWith("\n") || text.EndsWith("\r");
                lines = new List<string>(Regex.Split(text, @"(?<=\n)|(?<=\r)(?!\n)"));
                if (lines[lines.Count - 1].Length == 0) lines.RemoveAt(lines.Count - 1);
            }

            private List<string> Find(string section, string key, string replacement)
            {
                var values = new List<string>();
                bool active = false;
                int insert = -1;
                for (int i = 0; i < lines.Count; i++)
                {
                    string line = lines[i].TrimEnd('\r', '\n');
                    Match header = Header.Match(line);
                    if (header.Success)
                    {
                        active = String.Equals(header.Groups[1].Value.Trim(), section, StringComparison.OrdinalIgnoreCase);
                        if (active) insert = i + 1;
                        continue;
                    }
                    if (!active) continue;
                    insert = i + 1;
                    Match field = Field.Match(line);
                    if (!field.Success || !String.Equals(field.Groups[1].Value, key, StringComparison.OrdinalIgnoreCase)) continue;
                    Group value = field.Groups[2];
                    string raw = value.Value;
                    bool quoted = raw.Length >= 2 && raw[0] == '"' && raw[raw.Length - 1] == '"';
                    values.Add(quoted ? raw.Substring(1, raw.Length - 2) : raw);
                    if (replacement == null) continue;
                    string next = quoted && !replacement.StartsWith("\"") ? "\"" + replacement + "\"" : replacement;
                    lines[i] = lines[i].Remove(value.Index, value.Length).Insert(value.Index, next);
                }
                if (replacement != null && values.Count == 0)
                {
                    if (insert < 0)
                    {
                        lines.Add("[" + section + "]" + newline);
                        insert = lines.Count;
                    }
                    lines.Insert(insert, key + "=" + replacement + newline);
                }
                return values;
            }

            internal List<string> Values(string section, string key) { return Find(section, key, null); }
            internal string Get(string section, string key)
            {
                List<string> values = Values(section, key);
                return values.Count == 0 ? null : values[values.Count - 1];
            }
            internal void Set(string section, string key, string value) { Find(section, key, value); }

            internal byte[] Bytes()
            {
                var text = new StringBuilder();
                for (int i = 0; i < lines.Count; i++)
                {
                    string line = lines[i];
                    if (i == lines.Count - 1 && !finalNewline) line = line.TrimEnd('\r', '\n');
                    text.Append(line);
                    if (i < lines.Count - 1 && !line.EndsWith("\n") && !line.EndsWith("\r")) text.Append(newline);
                }
                byte[] mark = encoding.GetPreamble();
                byte[] body = encoding.GetBytes(text.ToString());
                byte[] result = new byte[mark.Length + body.Length];
                mark.CopyTo(result, 0);
                body.CopyTo(result, mark.Length);
                return result;
            }
        }
    }
}
