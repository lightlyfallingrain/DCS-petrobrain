"""Run the MI service process (`plans/bl15-mission-start/plan-stage2.md`
Implementation Plan Stage 2) -- `python -m service`, U3's own Mac
terminal tab, started by hand, questions typed directly into this
process's stdin.

Usage: python -m service [--host HOST] [--port PORT]
           [--readings-dir DIR] [--world-model-url URL]
           [--ollama-model MODEL] [--ollama-url URL]
"""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path

from player_intent.main import (
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OLLAMA_URL,
    DEFAULT_WORLD_MODEL_URL,
)
from service.runs import RunManager
from service.server import (
    DEFAULT_HOST,
    DEFAULT_PORT,
    DEFAULT_STATIC_DIR,
    MissionInterpreterServer,
)
from service.store import ReadingStore

logger = logging.getLogger(__name__)

#: `--readings-dir`'s own default -- outside the repo, beside the
#: world-models directory (plan Stage 1: "third-party missions never
#: near version control"), never committed and never read by any other
#: subproject directly (the HTTP seam is the only way in).
DEFAULT_READINGS_DIR = Path("~/dcs-petrobrain-mission-readings").expanduser()


#: Set by `run-scripts/petrobrain.env` (sourced by run-mission-interpreter.sh);
#: the LAN address to print for a browser on another machine.
_LAN_IP_ENV = "MISSION_INTERPRETER_IP"


def brief_page_urls(host: str, port: int, lan_ip: str | None) -> list[str]:
    """The pilot brief page's address(es) to print at startup: the bound
    host itself, or for a wildcard bind `localhost` plus the LAN address
    from `petrobrain.env` when one is set."""
    if host not in ("0.0.0.0", "::", ""):
        return [f"http://{host}:{port}/"]
    urls = [f"http://localhost:{port}/"]
    if lan_ip:
        urls.append(f"http://{lan_ip}:{port}/")
    return urls


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=DEFAULT_HOST, help="listener host")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="listener port")
    parser.add_argument(
        "--readings-dir",
        type=Path,
        default=DEFAULT_READINGS_DIR,
        help=f"per-mission-key readings store root (default: {DEFAULT_READINGS_DIR})",
    )
    parser.add_argument(
        "--world-model-url",
        default=DEFAULT_WORLD_MODEL_URL,
        help=f"world-model API base URL (default: {DEFAULT_WORLD_MODEL_URL})",
    )
    parser.add_argument(
        "--ollama-model",
        default=DEFAULT_OLLAMA_MODEL,
        help=f"Ollama model name (default: {DEFAULT_OLLAMA_MODEL})",
    )
    parser.add_argument(
        "--ollama-url",
        default=DEFAULT_OLLAMA_URL,
        help=f"Ollama daemon base URL (default: {DEFAULT_OLLAMA_URL})",
    )
    parser.add_argument(
        "--static-dir",
        type=Path,
        default=DEFAULT_STATIC_DIR,
        help=(
            "pilot brief page's static assets directory "
            f"(default: {DEFAULT_STATIC_DIR})"
        ),
    )
    parser.add_argument(
        "--chart-viewer-url",
        default=None,
        help="raster chart viewer base URL the brief page's Map tab embeds, "
        "e.g. http://<ip>:7801/ (default: none, the Map tab says so)",
    )
    parser.add_argument(
        "--body-layer-url",
        default=None,
        help="body-layer waypoint API base URL, e.g. http://<ip>:7805 (default: none, "
        "Send answers 503)",
    )
    parser.add_argument(
        "--no-questions",
        action="store_true",
        help="do not ask the player questions (MI-B7: nothing consumes "
        "the answers yet)",
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="rebuild each mission's understanding from scratch: the first "
        "time a mission starts in this session, its stored reading is "
        "deleted first",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="log every request at DEBUG level",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    args.readings_dir.mkdir(parents=True, exist_ok=True)
    store = ReadingStore(args.readings_dir)
    manager = RunManager(
        store,
        world_model_url=args.world_model_url,
        ollama_model=args.ollama_model,
        ollama_url=args.ollama_url,
        ask_questions=not args.no_questions,
        rebuild=args.rebuild,
    )
    server = MissionInterpreterServer(
        store,
        manager,
        host=args.host,
        port=args.port,
        static_dir=args.static_dir,
        chart_viewer_url=args.chart_viewer_url,
        body_layer_url=args.body_layer_url,
    )
    server.open()
    logger.info(
        "mission-interpreter service ready (readings_dir=%s)", args.readings_dir
    )
    for url in brief_page_urls(args.host, server.port, os.environ.get(_LAN_IP_ENV)):
        print(f"Pilot brief page: {url}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()


if __name__ == "__main__":
    main()
