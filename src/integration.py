"""Day 2 CLI for offline handovers and explicit read-only Notion checks."""

import argparse
import json
import re
import sys
from datetime import UTC, datetime
from io import StringIO
from os import getenv
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

from dotenv import dotenv_values
from requests import Session

from src.input_validation import Handover, InputError, load_handover
from src.notion_client import DestinationError, NotionClient, PROPERTY_TYPES, STATUS
from src.output_validation import MOCK_TARGET, PayloadError, build_payload, content_hash, normalize_uuid


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
CONFIG_PATH = ROOT / ".env"
RUNS = ROOT / "runtime" / "runs"


class CliError(Exception):
    """Only fixed, safe error codes may reach the console."""


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        # argparse normally repeats unknown arguments, which may contain private values.
        raise CliError("CLI_ARGUMENTS")


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = Parser(prog="python -m src.integration", allow_abbrev=False)
    parser.add_argument("source", type=Path, nargs="?", help="Synthetic handover JSON")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--mock", dest="mode", action="store_const", const="mock", help="Offline mock (default)")
    modes.add_argument("--validate-only", dest="mode", action="store_const", const="validate-only")
    modes.add_argument("--check-destination", dest="mode", action="store_const", const="check-destination",
                       help="Read-only Notion preflight without a source file")
    modes.add_argument("--live", dest="mode", action="store_const", const="live", help="Disabled")
    parser.set_defaults(mode="mock")
    args = parser.parse_args(argv)
    if args.mode == "check-destination" and args.source is not None:
        raise CliError("CLI_ARGUMENTS")
    if args.mode in ("validate-only", "mock") and args.source is None:
        raise CliError("CLI_ARGUMENTS")
    return args


def _notion_config() -> tuple[str, str]:
    keys = ("NOTION_TOKEN", "NOTION_DATA_SOURCE_ID")
    values = {key: getenv(key) for key in keys}
    if not all(values.values()):
        try:
            with CONFIG_PATH.open(encoding="utf-8-sig") as stream:
                setting = re.compile(r"^\s*(?:export\s+)?NOTION_(TOKEN|DATA_SOURCE_ID)\s*=")
                lines = (line for line in stream if setting.match(line))
                local = dotenv_values(stream=StringIO("".join(lines)), interpolate=False)
        except FileNotFoundError:
            local = {}
        except (OSError, UnicodeError):
            raise CliError("CONFIG_INVALID") from None
        values = {key: values[key] or local.get(key) for key in keys}
    token, target = ((values[key] or "").strip() for key in keys)
    if not token or not target:
        raise CliError("CONFIG_MISSING")
    try:
        target = normalize_uuid(target)
    except PayloadError:
        raise CliError("CONFIG_INVALID") from None
    if target == MOCK_TARGET or not token.isascii() or not token.isprintable():
        raise CliError("CONFIG_INVALID")
    return token, target


def _selected(source: Handover) -> list[dict]:
    closure_selected = any(r.field_id == "vest" and r.status == "selected" for r in source.specifications)
    selected = []
    for row in source.specifications:
        if row.status != "selected":
            continue
        item = row.model_dump(include={"field_id", "field_label", "option_labels"})
        if row.field_id == "vestCount" and not closure_selected:
            item["option_labels"] = [f"{source.neutral_button_rows} button rows"]
        selected.append(item)
    if len(json.dumps(selected, ensure_ascii=False, separators=(",", ":")).encode()) > 32 * 1024:
        raise CliError("PROJECTION_TOO_LARGE")
    return selected


def _mock_page(source: Handover, run: dict) -> dict:
    original = run["source"] == json.loads((EXAMPLES / "three-piece.json").read_bytes())
    if original:
        result = json.loads((EXAMPLES / "llm_response_illustrative.json").read_bytes())
    else:
        pieces = next(r.option_ids[0] for r in source.specifications if r.field_id == "pieces")
        result = {
            "summary": f"{pieces.capitalize()}-piece men's lounge suit with trousers.",
            "source_field_ids": ["cut", "type", "lower", "pieces"],
        }
    payload = build_payload(source, result, MOCK_TARGET)
    run.update(mock_result=result, payload=payload, usage=None)
    receipt = json.loads((EXAMPLES / "notion_response_mock.json").read_bytes())
    # Keep the original receipt independent. Adapt only source-specific properties otherwise.
    if not original:
        for name in ("Name", "Design ID", "Content Hash"):
            receipt["properties"][name].update(payload["properties"][name])
    return receipt


def _run_mock(source: Handover, run: dict) -> None:
    """Exercise both Notion methods with an isolated in-memory transport."""
    run["stage"] = "mock-preflight"
    http = Mock(spec_set=["get", "post"])
    properties = {name: {"type": kind} for name, kind in PROPERTY_TYPES}
    properties["Status"]["select"] = {"options": [{"name": STATUS}]}
    http.get.return_value.status_code = 200
    http.get.return_value.json.return_value = {
        "object": "data_source", "id": MOCK_TARGET, "properties": properties,
    }
    client = NotionClient(http, MOCK_TARGET)
    client.preflight()

    run["stage"] = "mock-payload"
    http.post.return_value.status_code = 200
    http.post.return_value.json.return_value = _mock_page(source, run)
    run["stage"] = "mock-create"
    try:
        run["receipt"] = client.create_page(
            run["payload"], source, run["mock_result"], confirmed=True, reserved=True
        )
    finally:
        run["destination_write_attempted"] = http.post.called


def _execute(args: argparse.Namespace, run: dict) -> None:
    if args.mode == "live":
        raise CliError("LIVE_DISABLED")
    if args.mode == "check-destination":
        run["stage"] = "configuration"
        token, target = _notion_config()
        run["stage"] = "preflight"
        with Session() as http:
            NotionClient(http, target, token=token).preflight()
        return

    run["stage"] = "input"
    source = load_handover(args.source)
    run.update(source=source.model_dump(), content_hash=content_hash(source))
    if args.mode == "mock":
        run["selected"] = _selected(source)
        _run_mock(source, run)


def _report(run: dict) -> int:
    try:
        RUNS.mkdir(parents=True, exist_ok=True)
        path = RUNS / f"{run['run_id']}.json"
        path.write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        print("stage=evidence error=EVIDENCE_FAILED", file=sys.stderr)
        return 1

    line = f"mode={run['mode']} stage={run['stage']} outcome={run['outcome']}"
    if "source" in run:
        line += f" rows={len(run['source']['specifications'])}"
    if run["error_code"]:
        line += f" error={run['error_code']}"
        if run.get("http_status"):
            line += f" HTTP={run['http_status']}"
        print(line, file=sys.stderr)
        return 2 if run["error_code"] == "CLI_ARGUMENTS" else 1
    print(line)
    return 0


def main(argv: list[str] | None = None) -> int:
    run = {
        "run_id": str(uuid4()), "timestamp": datetime.now(UTC).isoformat(),
        "mode": "unknown", "stage": "arguments", "outcome": "failed",
        "error_code": None, "destination_write_attempted": False,
    }
    try:
        args = _arguments(argv)
        run["mode"] = args.mode
        _execute(args, run)
        run["outcome"] = "success"
    except CliError as exc:
        run["error_code"] = str(exc)
    except InputError as exc:
        run["error_code"] = exc.code
    except DestinationError as exc:
        run.update(error_code=exc.code, http_status=exc.status, retry_after=exc.retry_after)
    except PayloadError:
        run["error_code"] = "INVALID_PAYLOAD"
    except Exception:
        # The CLI boundary must never print a raw request, path or configuration value.
        run["error_code"] = "INTERNAL_ERROR"
    return _report(run)


if __name__ == "__main__":
    raise SystemExit(main())
