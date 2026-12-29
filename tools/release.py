"""Build and verify local release candidates on the current OS. Never publish."""

import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import sysconfig
import tarfile
import tomllib
import zipfile
from importlib import metadata
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
VERSION = PROJECT["version"]
NAME = f"laddu-{VERSION}"
SYSTEM = {"linux": "linux", "win32": "windows", "darwin": "macos"}[sys.platform]
ARCH = platform.machine().lower().replace("amd64", "x86_64")
TARGET = f"{NAME}-{SYSTEM}-{ARCH}"
EXE = "laddu.exe" if os.name == "nt" else "laddu"
ASSETS = ("laddu/gui/laddu.svg", "laddu/voice/keywords.txt")


def check_paths(names: list[str]) -> None:
    """Reject sensitive files or unsafe paths before accepting any archive."""
    for name in names:
        path = PurePosixPath(name.replace("\\", "/").casefold())
        if path.is_absolute() or ".." in path.parts or ":" in name:
            raise ValueError("Unsafe archive path")
        for part in path.parts:
            if (
                part in {".git", ".models", ".browsers", ".local-browsers", ".venv"}
                or (part.startswith(".env") and part != ".env.example")
                or ".sqlite" in part
                or part.endswith(
                    (".db", ".log", ".onnx", ".gguf", ".key", ".env", ".pfx")
                )
                or (
                    part.endswith(".pem")
                    and path.parts[-2:] != ("certifi", "cacert.pem")
                )
            ):
                raise ValueError("Private or optional data in build output")


def check_template(path: Path) -> None:
    """An example file is distributable only with empty credential fields."""
    from dotenv import dotenv_values

    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a local configuration template")
    fields = dotenv_values(path, interpolate=False)
    if any(
        value and key.upper().endswith(("_KEY", "PASSWORD", "TOKEN", "SECRET"))
        for key, value in fields.items()
    ):
        raise ValueError("Remove credentials from the configuration template")


def smoke(exe: Path, home: Path, *, standalone: bool) -> None:
    """Test the installed program outside the repository with disposable data."""
    env = {
        k: v
        for k, v in os.environ.items()
        if k.lower()
        not in {
            "pythonpath",
            "pythonhome",
            "openai_api_key",
            "openai_model",
            "user_name",
            "assistant_name",
            "llm_provider",
            "log_level",
            "debug",
            "wake_word",
        }
    }
    env.update(
        XDG_DATA_HOME=str(home),
        LOCALAPPDATA=str(home),
        HOME=str(home),
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
    )

    def run(*args: str, commands: str = "") -> str:
        result = subprocess.run(
            [exe, *args],
            cwd=home,
            env=env,
            input=commands,
            text=True,
            stdout=subprocess.PIPE,
            timeout=60,
            check=True,
        )
        return result.stdout

    if run("--version").strip() != f"Laddu {VERSION}":
        raise RuntimeError("Mismatched executable version")
    options = ("--offline", "--llm", "off")
    run(*options, commands="remember my color is blue\nexit\n")
    reply = run(*options, commands="recall color\nopen github\nexit\n")
    if not all(text in reply for text in ("blue", "unavailable in offline", "Goodbye")):
        raise RuntimeError("Offline CLI, memory or browser restrictions failed")
    if standalone:
        print(run("--check").strip())


def python_packages(work: Path, output: Path) -> None:
    """Build wheel from sdist and test its console script in a clean core venv."""
    subprocess.run(["uv", "build", "--offline", "-o", output], cwd=ROOT, check=True)
    wheel = output / f"{NAME}-py3-none-any.whl"
    with tarfile.open(output / f"{NAME}.tar.gz") as source:
        check_paths(source.getnames())
        for required in (
            "uv.lock",
            "tools/release.py",
            "tests/test_release.py",
            "tools/pyinstaller/rthooks.dat",
            "tools/pyinstaller/rthooks/laddu_qt.py",
        ):
            source.getmember(f"{NAME}/{required}")
    with zipfile.ZipFile(wheel) as archive:
        check_paths(archive.namelist())
        for asset in ASSETS:
            if archive.read(asset) != (ROOT / "src" / asset).read_bytes():
                raise RuntimeError(f"Missing or incorrect {asset}")
    venv = work / "venv"
    scripts = venv / ("Scripts" if os.name == "nt" else "bin")
    subprocess.run(
        ["uv", "sync", "--offline", "--locked", "--no-dev", "--no-install-project"],
        cwd=ROOT,
        env={**os.environ, "UV_PROJECT_ENVIRONMENT": str(venv)},
        check=True,
    )
    subprocess.run(
        ["uv", "pip", "install", "--offline", "--python", venv, "--no-deps", wheel],
        check=True,
    )
    subprocess.run(["uv", "pip", "check", "--python", venv], check=True)
    smoke(scripts / EXE, work / "wheel-home", standalone=False)


def notices(bundle: Path) -> None:
    """Preserve available license files for review against the dependency list."""
    folder = bundle / "notices"
    folder.mkdir()
    for base in (Path(sysconfig.get_path("stdlib")), Path(sys.base_prefix)):
        if (base / "LICENSE.txt").is_file():
            shutil.copyfile(base / "LICENSE.txt", folder / "Python.txt")
            break
    locked = tomllib.loads((ROOT / "uv.lock").read_text("utf-8"))
    packages = [f"Python {platform.python_version()}"]
    for item in locked["package"]:
        try:
            dist = metadata.distribution(item["name"])
        except metadata.PackageNotFoundError:
            continue
        packages.append(f"{item['name']}=={dist.version}")
        for file in dist.files or ():
            if not file.parts[0].endswith(".dist-info") or ".." in file.parts:
                continue
            if not file.name.lower().startswith(("license", "notice", "copying")):
                continue
            dest = folder / file
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dist.locate_file(file), dest)
    (folder / "build-environment.txt").write_text("\n".join(packages) + "\n", "utf-8")


def anonymize(info: tarfile.TarInfo) -> tarfile.TarInfo:
    return info.replace(uid=0, gid=0, uname="", gname="", deep=False)


def native_package(work: Path, output: Path) -> None:
    """Freeze in a fresh directory and test the actual unpacked archive."""
    import PyInstaller

    # Reuse the pinned, unmodified Qt initializer only for graphical sessions.
    hooks = Path(PyInstaller.__file__).parent / "hooks" / "rthooks"
    if not (hooks / "pyi_rth_pyside6.py").is_file():
        raise RuntimeError("Check the locked PyInstaller Qt hook before packaging")
    flags = [
        "--additional-hooks-dir",
        ROOT / "tools/pyinstaller",
        "--paths",
        hooks,
        "--onedir",
        "--noupx",
        "--name",
        "laddu",
        "--log-level",
        "WARN",
        "--specpath",
        work,
        "--workpath",
        work / "build",
        "--distpath",
        work / "app",
        "--copy-metadata",
        "pywhispercpp",
        "--hidden-import",
        "PySide6.QtSvg",
        "--exclude-module",
        "pytest",
        "--exclude-module",
        "tkinter",
        # Only the build tools need setuptools. Its runtime hook imports it eagerly.
        "--exclude-module",
        "setuptools",
    ]
    for asset in ASSETS:
        flags.extend(["--add-data", f"{ROOT / 'src' / asset}:{Path(asset).parent}"])
    if os.name != "nt":
        flags.extend(
            [
                "--exclude-module",
                "laddu.platforms.windows_desktop",
                "--exclude-module",
                "laddu.platforms.windows_devices",
            ]
        )
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", *flags, "src/laddu/standalone.py"],
        cwd=ROOT,
        check=True,
    )
    bundle = work / "app" / "laddu"
    shutil.copyfile(ROOT / "docs/release.md", bundle / "START-HERE.md")
    shutil.copyfile(ROOT / ".env.example", bundle / ".env.example")
    notices(bundle)
    check_paths([p.relative_to(bundle).as_posix() for p in bundle.rglob("*")])
    unpack = work / "extracted"
    if os.name == "nt":
        archive = shutil.make_archive(
            str(output / TARGET), "zip", bundle.parent, "laddu"
        )
        shutil.unpack_archive(archive, unpack)
    else:
        path = output / f"{TARGET}.tar.gz"
        with tarfile.open(path, "w:gz", compresslevel=5) as tar:
            tar.add(bundle, arcname="laddu", filter=anonymize)
        with tarfile.open(path) as tar:
            tar.extractall(unpack, filter="data")
    smoke(unpack / "laddu" / EXE, work / "native-home", standalone=True)


def checksums(output: Path) -> None:
    lines = []
    for path in sorted(output.iterdir()):
        if path.name.startswith("."):
            continue
        with path.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        lines.append(f"{digest}  {path.name}\n")
    (output / "SHA256SUMS").write_text("".join(lines), "ascii", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / TARGET)
    destination = parser.parse_args().output.resolve()
    if destination.exists():
        parser.error("Output already exists. Choose a fresh --output directory.")
    check_template(ROOT / ".env.example")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as directory:
        work = Path(directory)
        output = work / "release"
        for sub in (output, work / "wheel-home", work / "native-home"):
            sub.mkdir()
        python_packages(work, output)
        native_package(work, output)
        checksums(output)
        output.rename(destination)
    print(f"Verified local candidate in {destination}")


if __name__ == "__main__":
    main()
