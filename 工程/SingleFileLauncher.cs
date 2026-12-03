using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Windows.Forms;

internal static class SingleFileLauncher
{
    private const string ExecutableName = "旅人工具箱.exe";
    private const string DataDirectory = "资料";
    private const string BackupDirectory = "部署备份";

    [STAThread]
    private static int Main(string[] args)
    {
        try
        {
            string local = Environment.GetEnvironmentVariable("LOCALAPPDATA");
            if (String.IsNullOrEmpty(local))
                local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            string cache = Path.GetFullPath(Path.Combine(local, "TravelerWorkshop", "单文件版"));
            string version;
            using (var reader = new StreamReader(Resource("Traveler.Version"), Encoding.ASCII))
                version = reader.ReadToEnd().Trim();
            if (version.Length != 64 || !Array.TrueForAll(version.ToCharArray(), Uri.IsHexDigit))
                throw new InvalidDataException("工具包的版本信息无效。");
            string application = Path.Combine(cache, "应用", version.Substring(0, 16));
            using (var gate = new Mutex(false, @"Local\TravelerWorkshop.SingleFile.Install"))
            {
                try { gate.WaitOne(); }
                catch (AbandonedMutexException) { }
                try
                {
                    if (!Directory.Exists(application))
                        Install(cache, application);
                }
                finally { gate.ReleaseMutex(); }
            }

            var start = new ProcessStartInfo(Path.Combine(application, ExecutableName))
            {
                Arguments = String.Join(" ", Array.ConvertAll(args, QuoteArgument)),
                WorkingDirectory = application,
                UseShellExecute = false
            };
            string runtime = Path.Combine(application, "_dotnet");
            start.EnvironmentVariables["DOTNET_ROOT"] = runtime;
            start.EnvironmentVariables["DOTNET_ROOT_X64"] = runtime;
            using (var child = Process.Start(start))
            {
                child.WaitForExit();
                return child.ExitCode;
            }
        }
        catch (Exception error)
        {
            string detail = "旅人工具箱启动失败。\r\n" + error.Message;
            if (args.Length >= 2 && args[0] == "--verify-pages")
            {
                try { File.WriteAllText(args[1], detail, Encoding.UTF8); }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
            }
            else
                MessageBox.Show(detail, "旅人工具箱", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    private static Stream Resource(string name)
    {
        var resource = Assembly.GetExecutingAssembly().GetManifestResourceStream(name);
        if (resource == null)
            throw new InvalidDataException("工具包缺少资源 " + name);
        return resource;
    }

    private static void Install(string cache, string application)
    {
        string stage = application + ".partial";
        ClearStage(stage);
        Directory.CreateDirectory(stage);
        Directory.CreateDirectory(Path.Combine(cache, DataDirectory));
        Directory.CreateDirectory(Path.Combine(cache, BackupDirectory));
        try
        {
            using (var payload = Resource("Traveler.Payload"))
            using (var archive = new ZipArchive(payload, ZipArchiveMode.Read))
            {
                foreach (var entry in archive.Entries)
                    Extract(entry, stage, cache);
            }
            if (!File.Exists(Path.Combine(stage, ExecutableName)))
                throw new InvalidDataException("工具包中缺少主程序。");
            MakeDataLink(stage, DataDirectory);
            MakeDataLink(stage, BackupDirectory);
            Directory.Move(stage, application);
        }
        catch
        {
            ClearStage(stage);
            throw;
        }
    }

    private static void Extract(ZipArchiveEntry entry, string stage, string cache)
    {
        string name = entry.FullName.Replace('/', '\\');
        string relative = name.TrimEnd('\\');
        bool directory = relative.Length != name.Length;
        if (relative.Length == 0 || Path.IsPathRooted(relative) || relative.Contains(":"))
            throw new InvalidDataException("工具包内的路径无效。");
        string[] parts = relative.Split('\\');
        foreach (var part in parts)
            if (part.Length == 0 || part == "." || part == "..")
                throw new InvalidDataException("工具包内的路径无效。");
        bool shared = String.Equals(parts[0], DataDirectory, StringComparison.OrdinalIgnoreCase);
        if (String.Equals(parts[0], BackupDirectory, StringComparison.OrdinalIgnoreCase))
        {
            if (directory && parts.Length == 1) return;
            throw new InvalidDataException("工具包中包含部署备份。");
        }
        string file = Path.Combine(shared ? cache : stage, relative);
        if (directory)
        {
            Directory.CreateDirectory(file);
            return;
        }
        Directory.CreateDirectory(Path.GetDirectoryName(file));
        // Only immutable, shipped catalog and license files are placed under the shared data path.
        string output = shared ? file + ".singlefile-new" : file;
        using (var source = entry.Open())
        using (var target = new FileStream(output, FileMode.Create, FileAccess.Write, FileShare.None))
        {
            source.CopyTo(target);
            if (target.Length != entry.Length)
                throw new InvalidDataException("文件解压不完整：" + relative);
        }
        if (shared)
        {
            if (File.Exists(file)) File.Replace(output, file, null);
            else File.Move(output, file);
        }
    }

    private static void MakeDataLink(string stage, string name)
    {
        var link = new ProcessStartInfo(
            Path.Combine(Environment.SystemDirectory, "cmd.exe"),
            "/d /c mklink /J \"" + name + "\" \"..\\..\\" + name + "\"")
        {
            WorkingDirectory = stage,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true
        };
        using (var process = Process.Start(link))
        {
            process.WaitForExit();
            if (process.ExitCode != 0)
                throw new IOException("无法连接工具箱的数据目录 “" + name + "”。 " + process.StandardError.ReadToEnd().Trim());
        }
    }

    private static void ClearStage(string stage)
    {
        if (!Directory.Exists(stage)) return;
        // Remove the two junctions before recursively deleting an interrupted extraction.
        foreach (string name in new[] { DataDirectory, BackupDirectory })
        {
            string link = Path.Combine(stage, name);
            if (Directory.Exists(link) && (File.GetAttributes(link) & FileAttributes.ReparsePoint) != 0)
                Directory.Delete(link);
        }
        Directory.Delete(stage, true);
    }

    private static string QuoteArgument(string value)
    {
        var encoded = new StringBuilder("\"");
        int backslashes = 0;
        foreach (char character in value)
        {
            if (character == '\\')
            {
                backslashes++;
                continue;
            }
            if (character == '"')
                encoded.Append('\\', backslashes * 2 + 1);
            else
                encoded.Append('\\', backslashes);
            encoded.Append(character);
            backslashes = 0;
        }
        return encoded.Append('\\', backslashes * 2).Append('"').ToString();
    }
}
