"""Read-only discovery of supported game installations on Windows."""
from collections import deque
from pathlib import Path
import ctypes
import os
import re
import tempfile
import winreg

from library import read_acf, valid


def local_drives():
    kernel = ctypes.windll.kernel32
    mask = kernel.GetLogicalDrives()
    roots = [Path(f"{chr(65 + i)}:/") for i in range(26) if mask & (1 << i)]
    return [root for root in roots if kernel.GetDriveTypeW(str(root)) in (2, 3)]


def registry_paths(key, value):
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view) as handle:
                    raw, _ = winreg.QueryValueEx(handle, value)
                if isinstance(raw, str) and raw.strip():
                    path = Path(os.path.expandvars(raw.strip().strip('"')))
                    if path.is_absolute():
                        yield path
            except OSError:
                continue


def steam_libraries(drives):
    clients = list(registry_paths(r"Software\Valve\Steam", "SteamPath"))
    clients.extend(registry_paths(r"Software\Valve\Steam", "InstallPath"))
    for root in drives:
        clients.extend(root / sub for sub in ("Steam", "SteamLibrary", "Program Files (x86)/Steam", "Program Files/Steam"))
    libraries = []
    for root in dict.fromkeys(clients):
        try:
            accessible = (root / "steamapps").is_dir()
        except OSError:
            accessible = False
        if not accessible:
            continue
        libraries.append(root)
        for file in (root / "steamapps/libraryfolders.vdf", root / "config/libraryfolders.vdf"):
            try:
                content = file.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue
            for raw in re.findall(r'^\s*"(?:path|\d+)"\s*"([^"]+)"', content, re.I | re.M):
                candidate = Path(raw.replace("\\\\", "\\"))
                if candidate.is_absolute():
                    libraries.append(candidate)
    return list(dict.fromkeys(libraries))


def steam_candidates(game, libraries):
    for library in libraries:
        apps = library / "steamapps"
        manifest = read_acf(apps / f"appmanifest_{game['app']}.acf")
        for name in dict.fromkeys((manifest.get("installdir"), game["folder"])):
            if name and Path(name).name == name:
                yield apps / "common" / name


def installed_game(game, root):
    """Require a real Windows player and adjacent game data, including outside Steam."""
    try:
        if not valid(game, root):
            return False
        data_dir = {"dragon": "DS", "blade": "ProjectPBZ", "meteor": "Game"}.get(game["id"])
        has_data = (root / data_dir).is_dir() if data_dir else (root / "UnityPlayer.dll").is_file()
        if not has_data:
            return False
        with (root / game["marker"]).open("rb") as file:
            head = file.read(64)
            if len(head) != 64 or head[:2] != b"MZ":
                return False
            file.seek(int.from_bytes(head[60:64], "little"))
            return file.read(4) == b"PE\0\0"
    except (OSError, ValueError):
        return False


SKIP = {"$recycle.bin", "system volume information", "$windows.~bt", ".git",
        "node_modules", ".venv", "__pycache__"}


def disk_matches(games, drives, ignored, stopped):
    markers = {Path(g["marker"]).name.casefold(): g for g in games}
    pending = deque(drives)
    while pending and markers and not stopped.is_set():
        folder = pending.popleft()
        if folder in ignored:
            continue
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    if stopped.is_set():
                        return
                    name = entry.name.casefold()
                    if name in SKIP:
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if folder.name.casefold()=="steamapps" and name in {"shadercache","downloading","temp"}:
                            continue
                        if not entry.is_junction():
                            pending.append(folder / entry.name)
                        continue
                    game = markers.get(name)
                    if game and entry.is_file(follow_symlinks=False):
                        marker = Path(game["marker"])
                        executable = Path(entry.path)
                        if not executable.match(str(marker)):
                            continue
                        candidate = executable.parents[len(marker.parts) - 1]
                        if installed_game(game, candidate):
                            del markers[name]
                            yield game["id"], candidate
        except OSError:
            continue


def discover(games, cached, stopped, *, drives=None, ignored=()):
    drives = local_drives() if drives is None else drives
    libraries = steam_libraries(drives)
    found = {}
    for game in games:
        if stopped.is_set():
            return
        key = game["id"]
        candidates = list(steam_candidates(game, libraries))
        uninstall = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\Steam App {game['app']}"
        candidates.extend(registry_paths(uninstall, "InstallLocation"))
        if isinstance(cached.get(key), str) and Path(cached[key]).is_absolute():
            candidates.append(Path(cached[key]))
        for folder in dict.fromkeys(candidates):
            if installed_game(game, folder):
                found[key] = str(folder.resolve())
                break
    yield dict(found)
    excluded = {Path(tempfile.gettempdir()), *(Path(x) for x in ignored)}
    if os.environ.get("SystemRoot"):
        excluded.add(Path(os.environ["SystemRoot"]))
    missing = [g for g in games if g["id"] not in found]
    for key, path in disk_matches(missing, drives, excluded, stopped):
        found[key] = str(path.resolve())
        yield dict(found)

