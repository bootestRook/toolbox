"""Compile the Unity Mono component against this game's own managed assemblies."""
from pathlib import Path
import subprocess
import sys


def compile_component(game, sources, output):
    managed = game / "MagicalPrincess_Data/Managed"
    sdk = subprocess.check_output(["dotnet", "--list-sdks"], text=True).splitlines()[-1]
    version, location = sdk.split(" [", 1)
    compiler = Path(location.rstrip("]")) / version / "Roslyn/bincore/csc.dll"
    references = ("mscorlib", "System", "System.Core", "netstandard", "Assembly-CSharp",
                  "UnityEngine.CoreModule", "UnityEngine.UI", "Unity.TextMeshPro", "UnityEngine.UIModule",
                  "Unity.Addressables", "Unity.ResourceManager", "Newtonsoft.Json")
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["dotnet", compiler, "/nologo", "/target:library", "/nostdlib+",
                    "/optimize+", "/deterministic+", "/utf8output", f"/out:{output}",
                    *(f"/reference:{managed / (name + '.dll')}" for name in references),
                    *sources], check=True)


if __name__ == "__main__":
    source = Path(__file__).resolve().parent
    game = Path(sys.argv[1])
    output = source.parents[1] / "模组/梦幻魔法公主/TravelerPrincess.dll"
    compile_component(game, sorted(source.glob("*.cs")), output)
