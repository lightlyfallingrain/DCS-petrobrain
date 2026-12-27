"""Run the `brain-layer` process: `POST /escalate` -> a `Decider` -> `GET
/replies/poll` (`plans/brain-layer/plan.md`).

`--decider stub` (the default, so `run-scripts/run-brain.sh` without the
flag keeps its meaning) wires `StubDecider`, `--stub-delay-s` reproducing
the plan's own worked scenario. `--decider tool_loop` wires
`ToolLoopDecider` (`plans/brain-tool-calls/plan.md`), the decider
body-layer's addressed turns need; `--decider ollama` wires
`OllamaDecider`, the classify/discriminate decider for the unaddressed
path. Both run a real local model behind `--brain-model` (default
`qwen3:4b-instruct-2507-q4_K_M`), sharing one `--num-ctx` and keep-alive
with the template picker. Nothing is loaded at startup: body-layer asks
for the warm-up (`plans/brain-tool-calls/plan.md` D7).

Usage: python -m brain_layer [--host HOST] [--port PORT]
           [--decider stub|ollama|tool_loop] [--stub-delay-s SECONDS]
           [--brain-model MODEL] [--ollama-url URL] [--num-ctx TOKENS]
           [--decide-timeout-s SECONDS]
"""

from __future__ import annotations

import argparse
import logging

from decider import (
    TOOL_LOOP_TIMEOUT_S,
    Decider,
    OllamaDecider,
    StubDecider,
    ToolLoopDecider,
)
from ollama_client import SHARED_KEEP_ALIVE, SHARED_NUM_CTX, OllamaClient
from server import (
    DEFAULT_DECIDE_TIMEOUT_S,
    DEFAULT_HOST,
    DEFAULT_PORT,
    BrainLayerServer,
)
from template_pick import (
    PICK_TIMEOUT_S,
    StubTemplatePicker,
    TemplatePicker,
)

logger = logging.getLogger(__name__)

#: D6's default (confirmed present in local Ollama). Never compiled into
#: any decision logic, only this flag's own default (D6: "no model name is
#: compiled into any logic").
DEFAULT_BRAIN_MODEL = "qwen3:4b-instruct-2507-q4_K_M"


def _build_decider(args: argparse.Namespace) -> Decider:
    """No warm-up here (plan D7): on the ground the mission interpreter's
    model may need the memory. Body-layer asks for one (`POST /warm_up`)
    once airborne and the mission interpreter is done."""
    if args.decider == "stub":
        return StubDecider(delay_s=args.stub_delay_s)
    if args.decider == "tool_loop":
        return ToolLoopDecider(
            model=args.brain_model,
            ollama_client=OllamaClient(
                base_url=args.ollama_url,
                timeout_s=TOOL_LOOP_TIMEOUT_S,
                keep_alive=SHARED_KEEP_ALIVE,
            ),
            num_ctx=args.num_ctx,
        )
    return OllamaDecider(
        model=args.brain_model,
        ollama_client=OllamaClient(
            base_url=args.ollama_url, keep_alive=SHARED_KEEP_ALIVE
        ),
        num_ctx=args.num_ctx,
    )


def _build_picker(args: argparse.Namespace) -> StubTemplatePicker | TemplatePicker:
    """The real template picker whenever a real decider runs (it shares
    the model, the daemon and the residency), the stub otherwise."""
    if args.decider == "stub":
        return StubTemplatePicker()
    client = OllamaClient(
        base_url=args.ollama_url, timeout_s=PICK_TIMEOUT_S, keep_alive=SHARED_KEEP_ALIVE
    )
    return TemplatePicker(
        model=args.brain_model, ollama_client=client, num_ctx=args.num_ctx
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=DEFAULT_HOST, help="listener host")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="listener port")
    parser.add_argument(
        "--decider",
        choices=("stub", "ollama", "tool_loop"),
        default="stub",
        help=(
            "which Decider to run behind POST /escalate (default: stub). "
            "'tool_loop' is ToolLoopDecider (plans/brain-tool-calls/plan.md), "
            "the one body-layer's addressed turns need; 'ollama' is the "
            "classify/discriminate decider for the unaddressed path."
        ),
    )
    parser.add_argument(
        "--stub-delay-s",
        type=float,
        default=0.0,
        help=(
            "artificial delay (seconds) StubDecider.decide sleeps before "
            "answering -- only meaningful with --decider stub."
        ),
    )
    parser.add_argument(
        "--brain-model",
        default=DEFAULT_BRAIN_MODEL,
        help=f"Ollama model tag for OllamaDecider (default: {DEFAULT_BRAIN_MODEL})",
    )
    parser.add_argument(
        "--ollama-url",
        default="http://127.0.0.1:11434",
        help="base URL of the Ollama daemon (default: Ollama's own default)",
    )
    parser.add_argument(
        "--num-ctx",
        type=int,
        default=SHARED_NUM_CTX,
        help=(
            "context length for every request to the shared model "
            f"(default: {SHARED_NUM_CTX}; plans/brain-tool-calls/plan.md D7)"
        ),
    )
    parser.add_argument(
        "--decide-timeout-s",
        type=float,
        default=DEFAULT_DECIDE_TIMEOUT_S,
        help="bound on one Decider.decide() call (see server.py's own docstring)",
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

    decider = _build_decider(args)
    picker = _build_picker(args)
    server = BrainLayerServer(
        decider,
        host=args.host,
        port=args.port,
        decide_timeout_s=args.decide_timeout_s,
        picker=picker,
        warm_up=decider.warm_up if isinstance(decider, ToolLoopDecider) else None,
    )
    server.open()
    logger.info(
        "brain-layer ready (decider=%s)",
        type(decider).__name__,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()


if __name__ == "__main__":
    main()
