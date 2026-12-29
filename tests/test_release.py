"""Release boundaries and worker dispatch, without sharing user data or devices."""

import ctypes
import hashlib
import os
import tarfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from laddu import __version__, standalone
from laddu.platforms import launch
from laddu.voice import models, session, worker
from tools import release


def test_release_version_and_assets(capsys: pytest.CaptureFixture[str]) -> None:
    assert __version__ == release.VERSION
    for name in release.ASSETS:
        assert (release.ROOT / "src" / name).is_file()
    with pytest.raises(SystemExit) as result:
        standalone.dispatch(["--version"])
    assert result.value.code == 0
    assert capsys.readouterr().out.strip() == f"Laddu {__version__}"


@pytest.mark.parametrize(
    "name",
    [
        ".env",
        "app/.ENV.production",
        "app/.models/ggml.bin",
        "app/debug.log",
        "app/memory.sqlite3-wal",
        "app/settings.sqlite",
        "app/key.pem",
        "app/data.db",
        "laddu/.browsers/chrome",
        "model.onnx",
        "app/../elsewhere",
        "/root",
        r"C:\private",
        r"folder\..\outside",
    ],
)
def test_release_rejects_private_files_and_bad_paths(name: str) -> None:
    release.check_paths(["laddu/.env.example", *release.ASSETS])
    with pytest.raises(ValueError):
        release.check_paths([name])


def test_checksums(tmp_path: Path) -> None:
    (tmp_path / "artifact.whl").write_bytes(b"wheel")
    release.checksums(tmp_path)
    expected = hashlib.sha256(b"wheel").hexdigest()
    assert (
        tmp_path / "SHA256SUMS"
    ).read_bytes() == f"{expected}  artifact.whl\n".encode()


def test_template_rejects_credentials_without_echoing(tmp_path: Path) -> None:
    template = tmp_path / ".env.example"
    template.write_text("OPENAI_API_KEY=\n", encoding="utf-8")
    release.check_template(template)
    template.write_text("OPENAI_API_KEY=private-value\n", encoding="utf-8")
    with pytest.raises(ValueError) as error:
        release.check_template(template)
    assert "private-value" not in str(error.value)
    release.check_paths(["laddu/_internal/certifi/cacert.pem"])


def test_bundle_does_not_run_arbitrary_modules(monkeypatch: pytest.MonkeyPatch) -> None:
    setup = Mock()
    monkeypatch.setattr(models, "install", setup)
    for args in (["-m", "os"], ["--offline", "--install-voice"], ["-c", "print(1)"]):
        with pytest.raises(SystemExit) as result:
            standalone.dispatch(args)
        assert result.value.code == 2
    setup.assert_not_called()
    assert standalone.dispatch(["--install-voice"]) == 0
    setup.assert_called_once_with(wake=True)


def test_frozen_voice_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    audio = Mock()
    monkeypatch.setattr(worker, "main", audio)
    prefix = ["-I", "-m", "laddu.voice.worker"]
    for args in (["listen", "99999"], ["speak", "private"], ["run"]):
        assert standalone.dispatch([*prefix, *args]) == 2
    audio.assert_not_called()
    for args in (
        ["listen", str(session.RECORD_SECONDS)],
        ["transcribe"],
        ["speak"],
        ["wake"],
    ):
        assert standalone.dispatch([*prefix, *args]) == 0
        audio.assert_called_with(*args)


def test_frozen_browser(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    pytest.importorskip("playwright")
    from laddu.browser import worker as browser

    monkeypatch.chdir(tmp_path)
    env = {"OPENAI_API_KEY": "private", "PLAYWRIGHT_NODEJS_PATH": "other"}
    monkeypatch.setattr(os, "environ", env)
    run = Mock()
    monkeypatch.setattr(browser, "run", run)
    assert standalone.dispatch(["-I", "-m", "laddu.browser.worker"]) == 0
    run.assert_called_once_with()
    assert "OPENAI_API_KEY" not in env and "PLAYWRIGHT_NODEJS_PATH" not in env
    assert env["PLAYWRIGHT_BROWSERS_PATH"] == str(tmp_path / ".browsers")


def test_frozen_device_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    operate = Mock()
    monkeypatch.setattr("laddu.platforms.windows_devices.operate", operate)
    monkeypatch.setattr(standalone, "sys", SimpleNamespace(platform="win32"))
    args = ["-I", "-m", "laddu.platforms.windows_devices", "volume", ""]
    assert standalone.dispatch(args) == 0
    operate.assert_called_once_with("volume", "")


def test_external_programs_use_system_libraries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(launch, "sys", SimpleNamespace(frozen=True, _MEIPASS="/bundle"))
    monkeypatch.setenv("OPENAI_API_KEY", "private")
    monkeypatch.setenv("LD_LIBRARY_PATH", "/bundle")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/system")
    monkeypatch.setenv("QT_PLUGIN_PATH", "/bundle/plugins")
    monkeypatch.setenv("PATH", os.pathsep.join(("/bundle", "/bin")))
    env = launch.external_environment()
    assert env["LD_LIBRARY_PATH"] == "/system"
    assert env["PATH"] == "/bin"
    assert "OPENAI_API_KEY" not in env and "QT_PLUGIN_PATH" not in env
    assert os.environ["LD_LIBRARY_PATH"] == "/bundle"


def test_dll_directory_restored_after_error(monkeypatch: pytest.MonkeyPatch) -> None:
    windows = SimpleNamespace(frozen=True, platform="win32", _MEIPASS="bundle")
    monkeypatch.setattr(launch, "sys", windows)
    dll = Mock()
    monkeypatch.setattr(ctypes, "windll", dll, raising=False)
    with pytest.raises(OSError):
        with launch.system_libraries():
            raise OSError("failed to launch")
    assert dll.kernel32.SetDllDirectoryW.call_args_list == [call(None), call("bundle")]


def test_native_tar_has_no_builder_identity(tmp_path: Path) -> None:
    app = tmp_path / "laddu"
    app.write_bytes(b"app")
    app.chmod(0o755)
    archive = tmp_path / "candidate.tar.gz"
    with tarfile.open(archive, "w:gz") as bundle:
        bundle.add(app, arcname=app.name, filter=release.anonymize)
    with tarfile.open(archive) as bundle:
        info = bundle.getmember("laddu")
        assert (info.uid, info.gid, info.uname, info.gname) == (0, 0, "", "")
        if os.name != "nt":
            assert info.mode & 0o111
