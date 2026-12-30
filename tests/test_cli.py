import pytest

from machi_ai.cli import build_parser, main


@pytest.fixture(autouse=True)
def isolated_data(tmp_path, monkeypatch):
    monkeypatch.setenv("MACHI_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MACHI_MODE", "lite")


def test_parser_reads_command_and_request():
    args = build_parser().parse_args(["route", "list files"])

    assert (args.command, args.request) == ("route", "list files")


def test_parser_rejects_unknown_command():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["delete"])


def test_route_without_request_exits():
    with pytest.raises(SystemExit, match="route requires a request"):
        main(["route"])
