from __future__ import annotations

import argparse
import json

from .config import Settings
from .hardware import detect_hardware
from .logger import configure_logging
from .routing import TaskRouter
from .server import create_server
from .storage import TaskStorage


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="machi-ai")
    parser.add_argument("command", choices=("inspect", "route", "serve"))
    parser.add_argument("request", nargs="?")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = Settings.load()
    settings.ensure_dirs()
    configure_logging(settings.log_path)
    storage = TaskStorage(settings.database_path)
    if args.command == "serve":
        server = create_server(settings, storage)
        print(f"MACHI AI listening at http://{settings.host}:{settings.port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return 0
    if args.command == "inspect":
        profile = detect_hardware(settings.data_dir)
        print(json.dumps(profile.to_dict(), indent=2))
        return 0
    if not args.request:
        raise SystemExit("route requires a request")
    print(json.dumps(TaskRouter(storage).route(args.request), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
