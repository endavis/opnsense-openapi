"""Tests for :mod:`opnsense_openapi.client_builder`.

A fake ``openapi-python-client`` (a small Python script on ``PATH``) stands in for the real
generator, which is not a dependency of this project.
"""

from __future__ import annotations

import json
import stat
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

import opnsense_openapi
from opnsense_openapi import client_builder
from opnsense_openapi.client_builder import (
    META_TYPES,
    PACKAGE_NAME,
    ClientBuildError,
    build_client,
    build_generator_command,
    check_generator_version,
    find_generator,
    project_dir_for,
    read_generator_version,
)

FakeInstaller = Callable[..., Path]

posix_only = pytest.mark.skipif(
    sys.platform == "win32", reason="the fake generator is a POSIX executable script"
)

FAKE = """#!{python}
import json, sys
from pathlib import Path

args = sys.argv[1:]
if args == ["--version"]:
    print("openapi-python-client version: {version}")
    sys.exit(0)
log = Path({log!r})
log.write_text(json.dumps(args))
config = json.loads(Path(args[args.index("--config") + 1]).read_text())
Path({log!r} + ".config").write_text(json.dumps(config))
if {fail}:
    sys.stderr.write("generator exploded: bad spec\\n" * 3)
    sys.exit(3)
out = Path(args[args.index("--output-path") + 1])
out.mkdir(parents=True, exist_ok=True)
(out / "__init__.py").write_text("")
"""


@pytest.fixture
def fake_generator(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeInstaller:
    """Install a fake generator on PATH; returns a function to configure it."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "generator-args.json"

    def install(version: str = "0.29.1", fail: bool = False, body: str | None = None) -> Path:
        script = bin_dir / "openapi-python-client"
        script.write_text(
            body or FAKE.format(python=sys.executable, version=version, log=str(log), fail=fail)
        )
        script.chmod(script.stat().st_mode | stat.S_IEXEC)
        return log

    monkeypatch.setenv("PATH", str(bin_dir))
    return install


# --------------------------------- the command -------------------------------


def test_command_has_a_valid_meta_the_package_name_config_and_the_spec() -> None:
    command = build_generator_command(
        "/bin/gen", Path("spec.json"), Path("out/pkg"), Path("cfg.json")
    )
    assert command == [
        "/bin/gen",
        "generate",
        "--path",
        "spec.json",
        "--output-path",
        str(Path("out/pkg")),
        "--meta",
        "none",
        "--config",
        "cfg.json",
    ]


def test_command_overwrite_and_meta() -> None:
    command = build_generator_command(
        "g", Path("s"), Path("o"), Path("c"), meta="uv", overwrite=True
    )
    assert command[command.index("--meta") + 1] == "uv"
    assert command[-1] == "--overwrite"


@pytest.mark.parametrize("meta", ["hatch", "setuptools", ""])
def test_command_rejects_a_meta_the_generator_does_not_accept(meta: str) -> None:
    with pytest.raises(ClientBuildError, match="Unknown --meta"):
        build_generator_command("g", Path("s"), Path("o"), Path("c"), meta=meta)


def test_every_documented_meta_builds() -> None:
    for meta in META_TYPES:
        build_generator_command("g", Path("s"), Path("o"), Path("c"), meta=meta)


def test_project_dir_for_none_is_the_package_itself() -> None:
    out = Path("out")
    assert project_dir_for(out, "none") == (out / PACKAGE_NAME, out)


def test_project_dir_for_other_meta_is_a_project_directory() -> None:
    out = Path("out")
    project, root = project_dir_for(out, "uv")
    assert project == out / "opnsense-openapi-client"
    assert root == project


# ------------------------------ generator version ----------------------------


@pytest.mark.parametrize("version", ["0.28.0", "0.28.4", "0.29.1", "0.30.0", "0.30.9"])
def test_tested_versions_pass(version: str) -> None:
    assert check_generator_version(version) is None


@pytest.mark.parametrize("version", ["0.27.1", "0.31.0", "1.0.0", "garbage", ""])
def test_untested_versions_fail(version: str) -> None:
    with pytest.raises(ClientBuildError, match="outside the tested range"):
        check_generator_version(version)


def test_untested_version_can_be_allowed_with_a_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level("WARNING"):
        message = check_generator_version("0.31.0", allow_untested=True)
    assert message is not None
    assert "0.31.0" in caplog.text


def test_find_generator_missing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(ClientBuildError, match="uv tool install"):
        find_generator()


@posix_only
def test_read_generator_version(fake_generator: FakeInstaller) -> None:
    fake_generator(version="0.28.4")
    assert read_generator_version(find_generator()) == "0.28.4"


@posix_only
def test_read_generator_version_without_output(
    fake_generator: FakeInstaller, tmp_path: Path
) -> None:
    fake_generator(body=f"#!{sys.executable}\nprint('hello')\n")
    with pytest.raises(ClientBuildError, match="Could not read the version"):
        read_generator_version(find_generator())


# ------------------------------- build_client --------------------------------


@posix_only
def test_build_runs_the_generator_for_the_resolved_spec_version(
    fake_generator: FakeInstaller,
    tmp_path: Path,
) -> None:
    log = fake_generator()
    out = tmp_path / "client"

    result = build_client("26.7.11_2", out)

    args = json.loads(log.read_text(encoding="utf-8"))
    assert args[args.index("--path") + 1].endswith("opnsense-26.7.11.json")
    assert args[args.index("--meta") + 1] == "none"
    assert result.spec_version == "26.7.11"
    assert result.generator_version == "0.29.1"
    assert result.project_dir == out.resolve() / PACKAGE_NAME
    assert result.import_root == out.resolve()
    assert (result.project_dir / "__init__.py").exists()
    config = json.loads(Path(str(log) + ".config").read_text(encoding="utf-8"))
    assert config == {"package_name_override": PACKAGE_NAME, "package_version_override": "26.7.11"}


@posix_only
def test_build_accepts_a_spec_path(fake_generator: FakeInstaller, tmp_path: Path) -> None:
    log = fake_generator()
    spec = tmp_path / "opnsense-27.1.json"
    spec.write_text("{}")

    result = build_client(spec, tmp_path / "out", meta="uv")

    assert result.spec_version == "27.1"
    assert (
        json.loads(log.read_text(encoding="utf-8"))[
            json.loads(log.read_text(encoding="utf-8")).index("--meta") + 1
        ]
        == "uv"
    )


@posix_only
def test_build_failure_carries_the_generator_error_output(
    fake_generator: FakeInstaller,
    tmp_path: Path,
) -> None:
    fake_generator(fail=True)
    with pytest.raises(ClientBuildError) as caught:
        build_client("26.7.11", tmp_path / "out")
    message = str(caught.value)
    assert "exit code 3" in message
    assert "generator exploded: bad spec" in message


@posix_only
def test_build_failure_keeps_only_the_end_of_a_long_error(
    fake_generator: FakeInstaller,
    tmp_path: Path,
) -> None:
    body = (
        f"#!{sys.executable}\nimport sys\n"
        "if sys.argv[1:] == ['--version']:\n    print('openapi-python-client version: 0.29.1')\n"
        "    sys.exit(0)\n"
        "sys.stderr.write('x' * 200000 + 'LAST')\nsys.exit(1)\n"
    )
    fake_generator(body=body)
    with pytest.raises(ClientBuildError) as caught:
        build_client("26.7.11", tmp_path / "out")
    assert str(caught.value).endswith("LAST")
    assert len(str(caught.value)) < 6000


@posix_only
def test_build_times_out(fake_generator: FakeInstaller, tmp_path: Path) -> None:
    body = (
        f"#!{sys.executable}\nimport sys, time\n"
        "if sys.argv[1:] == ['--version']:\n    print('openapi-python-client version: 0.29.1')\n"
        "    sys.exit(0)\n"
        "time.sleep(30)\n"
    )
    fake_generator(body=body)
    with pytest.raises(ClientBuildError, match=r"did not finish within 0\.5 seconds"):
        build_client("26.7.11", tmp_path / "out", timeout=0.5)


@posix_only
def test_build_refuses_an_untested_generator(fake_generator: FakeInstaller, tmp_path: Path) -> None:
    log = fake_generator(version="0.10.0")
    with pytest.raises(ClientBuildError, match="outside the tested range"):
        build_client("26.7.11", tmp_path / "out")
    assert not log.exists()
    build_client("26.7.11", tmp_path / "out", allow_untested_generator=True)
    assert log.exists()


@posix_only
def test_build_refuses_an_existing_client_unless_overwriting(
    fake_generator: FakeInstaller,
    tmp_path: Path,
) -> None:
    log = fake_generator()
    out = tmp_path / "out"
    build_client("26.7.11", out)
    with pytest.raises(ClientBuildError, match="already exists"):
        build_client("26.7.11", out)
    build_client("26.7.11", out, overwrite=True)
    assert "--overwrite" in json.loads(log.read_text(encoding="utf-8"))


def test_build_without_generator_names_the_install_command(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(ClientBuildError, match="is not on PATH"):
        build_client("26.7.11", tmp_path / "out")


def test_build_with_an_unknown_version_fails_before_looking_for_the_generator(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(ClientBuildError, match="version"):
        build_client("1.1.1", tmp_path / "out")


def test_build_refuses_an_output_directory_inside_the_package(tmp_path: Path) -> None:
    package_dir = Path(opnsense_openapi.__file__).resolve().parent
    for inside in (package_dir, package_dir / "generated", package_dir / "specs" / "x"):
        with pytest.raises(ClientBuildError, match="inside the installed package"):
            build_client("26.7.11", inside)
    assert not (package_dir / "generated").exists()


def test_the_tested_range_is_documented_as_a_specifier() -> None:
    assert client_builder.generator_version_range() == ">=0.28.0,<0.31.0"
