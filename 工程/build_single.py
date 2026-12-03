"""Package the built Windows x64 toolbox and its desktop runtime as one EXE."""
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile
import os
import subprocess


ROOT = Path(__file__).resolve().parent.parent
EXE = "旅人工具箱.exe"
DOTNET = Path(os.environ["ProgramFiles"]) / "dotnet"


def add_tree(archive, source, prefix):
    if not source.is_dir():
        raise FileNotFoundError(source)
    for folder, dirs, files in os.walk(source):
        dirs[:] = sorted(name for name in dirs if name != "__pycache__")
        base = prefix / Path(folder).relative_to(source)
        archive.write(folder, base.as_posix() + "/")
        for name in sorted(files):
            archive.write(Path(folder) / name, (base / name).as_posix())


def add_desktop_runtime(archive):
    frameworks = [Path("shared/Microsoft.WindowsDesktop.App"),
                  Path("shared/Microsoft.NETCore.App"), Path("host/fxr")]
    versions = [p.name for p in (DOTNET / frameworks[0]).glob("10.0.*")
                if p.name.split(".")[-1].isdigit() and
                all((DOTNET / part / p.name).is_dir() for part in frameworks)]
    if not versions:
        raise RuntimeError("需要 Windows x64 .NET 10 桌面运行时")
    version = max(versions, key=lambda v: tuple(map(int, v.split("."))))
    for part in frameworks:
        add_tree(archive, DOTNET / part / version, Path("_dotnet") / part / version)
    for name in ("dotnet.exe", "LICENSE.txt", "ThirdPartyNotices.txt"):
        archive.write(DOTNET / name, "_dotnet/" + name)


def build():
    output = ROOT / "单文件版"
    output.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=output, prefix="build-") as work:
        staging = Path(work)
        payload = staging / "payload.zip"
        with ZipFile(payload, "w", compression=ZIP_DEFLATED, compresslevel=4) as archive:
            archive.write(ROOT / EXE, EXE)
            for name in ("界面", "模组", "运行库", "组件"):
                add_tree(archive, ROOT / name, Path(name))
            for game in ("不问凡尘", "挂机破坏神", "梦之形", "生存日志", "太吾异世劫", "无休仙途", "最后纪元"):
                data = Path("资料") / game
                archive.write(ROOT / data, data.as_posix() + "/")
                licenses = data / "licenses"
                if (ROOT / licenses).is_dir():
                    add_tree(archive, ROOT / licenses, licenses)
            catalog = Path("资料/太吾异世劫/catalog.json")
            archive.write(ROOT / catalog, catalog.as_posix())
            add_desktop_runtime(archive)

        with payload.open("rb") as file:
            version = file_digest(file, "sha256").hexdigest()
        (staging / "version.txt").write_text(version, encoding="ascii")
        print(f"资源包 {payload.stat().st_size:,} 字节，版本 {version[:16]}", flush=True)
        compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        subprocess.run([
            str(compiler), "/nologo", "/target:winexe", "/platform:x64", "/optimize+",
            "/codepage:65001", "/reference:System.IO.Compression.dll",
            "/reference:System.IO.Compression.FileSystem.dll", "/reference:System.Windows.Forms.dll",
            "/resource:payload.zip,Traveler.Payload", "/resource:version.txt,Traveler.Version",
            "/win32icon:" + str(ROOT / "界面/手册.ico"), "/out:" + EXE,
            str(ROOT / "工程/SingleFileLauncher.cs"),
        ], cwd=staging, check=True)
        os.replace(staging / EXE, output / EXE)
    print(output / EXE, flush=True)


if __name__ == "__main__":
    build()
