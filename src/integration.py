"""CLI and submission workflow for validated synthetic handovers."""

import argparse
import json
import re
import sys
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import asdict
from io import StringIO
from os import getenv
from pathlib import Path
from unittest.mock import Mock

from dotenv import dotenv_values
from openai import DefaultHttpxClient, OpenAI
from requests import Session

from src.confirmation import confirm_privacy, review_delivery
from src.evidence import EvidenceError, new_run, prepare, prepare_delivery, record_outcome, validated_delivery_receipt
from src.input_validation import Handover, InputError, load_handover, selected_preferences
from src.llm_transform import DEFAULT_MODEL, TransformError, transform
from src.notion_client import FAILED, MAX_RETRY_AFTER, UNCERTAIN, DestinationError, NotionClient, PROPERTY_TYPES, STATUS
from src.operator_messages import operator_guidance
from src.output_validation import (
    MOCK_TARGET, PayloadError, SummaryError, build_payload, content_hash, normalize_uuid,
    parse_summary_json,
)
from src.registry import Registry, RegistryError, RetryApproval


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
    modes.add_argument("--live", dest="mode", action="store_const", const="live",
                       help="Submit a synthetic export after interactive review")
    parser.set_defaults(mode="mock")
    args = parser.parse_args(argv)
    if args.mode == "check-destination" and args.source is not None:
        raise CliError("CLI_ARGUMENTS")
    if args.mode != "check-destination" and args.source is None:
        raise CliError("CLI_ARGUMENTS")
    return args


def _settings(*keys: str) -> dict[str, str]:
    """Read only requested settings, with nonempty process values taking precedence."""
    values = {key: getenv(key) for key in keys}
    if not all(values.values()):
        try:
            with CONFIG_PATH.open(encoding="utf-8-sig") as stream:
                names = "|".join(re.escape(key) for key in keys)
                setting = re.compile(rf"^\s*(?:export\s+)?(?:{names})\s*=")
                lines = (line for line in stream if setting.match(line))
                local = dotenv_values(stream=StringIO("".join(lines)), interpolate=False)
        except FileNotFoundError:
            local = {}
        except (OSError, UnicodeError):
            raise CliError("CONFIG_INVALID") from None
        values = {key: values[key] or local.get(key) for key in keys}
    return {key: (values[key] or "").strip() for key in keys}


def _notion_config() -> tuple[str, str]:
    settings = _settings("NOTION_TOKEN", "NOTION_DATA_SOURCE_ID")
    token, target = settings["NOTION_TOKEN"], settings["NOTION_DATA_SOURCE_ID"]
    if not token or not target:
        raise CliError("CONFIG_MISSING")
    try:
        target = normalize_uuid(target)
    except PayloadError:
        raise CliError("CONFIG_INVALID") from None
    if target == MOCK_TARGET or not token.isascii() or not token.isprintable():
        raise CliError("CONFIG_INVALID")
    return token, target


def _openai_client(stack: ExitStack) -> OpenAI:
    config = _settings("OPENAI_API_KEY", "OPENAI_MODEL")
    key = config["OPENAI_API_KEY"]
    if not key:
        raise CliError("CONFIG_MISSING")
    if (not key.isascii() or not key.isprintable()
            or (config["OPENAI_MODEL"] or DEFAULT_MODEL) != DEFAULT_MODEL
            or getenv("OPENAI_CUSTOM_HEADERS")):
        raise CliError("CONFIG_INVALID")
    http = stack.enter_context(DefaultHttpxClient(trust_env=False, follow_redirects=False))
    return OpenAI(api_key=key, base_url="https://api.openai.com/v1", http_client=http,
                  timeout=30, max_retries=0)


def _read_operator(prompt: str) -> str:
    if not sys.stdin.isatty():
        raise EOFError
    return input(prompt)


def _mock_summary(source: Handover, original: bool) -> dict:
    if original:
        raw = (EXAMPLES / "llm_response_illustrative.json").read_text(encoding="utf-8")
    else:
        pieces = next(row.option_ids[0] for row in source.specifications if row.field_id == "pieces")
        raw = json.dumps({
            "summary": f"{pieces.capitalize()}-piece men's lounge suit with trousers.",
            "source_field_ids": ["cut", "type", "lower", "pieces"],
        })
    return parse_summary_json(raw, source).model_dump()


def _retry_approval(registry: Registry, source: Handover, read: Callable[[str], str]) -> RetryApproval | None:
    try:
        registry.check(source)
    except RegistryError as exc:
        if exc.code != FAILED or not exc.attempt_id or exc.retry_after:
            raise
        try:
            answer = read(
                f"Previous POST was rejected (HTTP {exc.status}). Review the rejection and verify that "
                "no page exists for this design. Type RETRY to attest to both and approve a new attempt: "
            )
        except (EOFError, KeyboardInterrupt):
            answer = ""
        if answer.strip() != "RETRY":
            raise CliError("OPERATOR_CANCELLED") from None
        retry = RetryApproval(exc.attempt_id, reviewed=True, verified_no_page=True, approved=True)
        registry.check(source, retry=retry)
        return retry
    return None


def _deliver(path: Path, run: dict, notion: NotionClient, registry: Registry, attempt: str,
             source: Handover, result: object, confirmed: bool) -> None:
    """Persist the receipt before finalizing SQLite. Publish success only after both writes."""
    receipt = None
    error = None
    try:
        reply = notion.create_page(run["payload"], source, result, confirmed=confirmed, reserved=True)
        receipt = validated_delivery_receipt(run, reply)
    except DestinationError as exc:
        if exc.status == 429 and exc.retry_after == "invalid":
            error = DestinationError(UNCERTAIN, "Unparseable Retry-After", 429, "invalid")
        else:
            error = exc
    except (Exception, KeyboardInterrupt):
        error = DestinationError(UNCERTAIN, "Write outcome unknown")

    run["destination_write_attempted"] = True
    if receipt is not None:
        run.update(destination_outcome="confirmed", stage="registry-finalization")
    try:
        _finalize_delivery(path, run, registry, attempt, error, receipt)
    except KeyboardInterrupt:
        # A registry commit may have completed. Both pending and success block replay.
        run.update(outcome="failed", error_code=UNCERTAIN)


def _finalize_delivery(path: Path, run: dict, registry: Registry, attempt: str,
                       error: DestinationError | None, receipt: dict[str, str] | None) -> None:
    try:
        final = record_outcome(
            path, run, attempted=True, error=error, receipt=receipt, registry_pending=receipt is not None,
        )
    except EvidenceError as exc:
        run.update(outcome="failed", error_code=str(exc))
        return
    run.update(final)
    try:
        if error is not None:
            registry.record_error(attempt, error)
        else:
            registry.succeed(attempt, final["receipt"])
    except (RegistryError, KeyboardInterrupt):
        # A pending or committed attempt continues to block replay after interruption.
        run.update(outcome="failed", error_code=UNCERTAIN)
        try:
            prepare(path, run)
        except EvidenceError:
            run["error_code"] = "EVIDENCE_FAILED"
        return

    if receipt is not None:
        completed = dict(run, stage="complete", outcome="success")
        try:
            prepare(path, completed)
        except EvidenceError as exc:
            run.update(outcome="failed", error_code=str(exc))
        else:
            run.update(completed)


def _submit(source: Handover, run: dict, notion: NotionClient, *,
            openai_client: OpenAI | None = None, model: str = DEFAULT_MODEL,
            openai_factory: Callable[[], OpenAI] | None = None,
            mock_summary: Callable[[Handover], dict] | None = None,
            read: Callable[[str], str] = input, display: Callable[[str], None] = print,
            retry_read: Callable[[str], str] | None = None) -> None:
    """Run the delivery workflow with caller-owned clients and no credential loading."""
    mode = run["mode"]
    if mode not in ("mock", "live"):
        raise CliError("CLI_ARGUMENTS")
    path = RUNS / f"{run['run_id']}.json"
    run["stage"] = "registry"
    registry = Registry(RUNS.parent, mode, notion.target)
    try:
        retry = _retry_approval(registry, source, retry_read or read)
    except CliError:
        run.update(record_outcome(path, run, cancelled=True))
        return
    run["stage"] = "privacy"
    if mode == "live" and not confirm_privacy(source, read=read, display=display):
        run.update(record_outcome(path, run, cancelled=True))
        return
    run.update(source=source.model_dump(), content_hash=content_hash(source))
    run["stage"] = "preflight"
    notion.preflight()
    run["stage"] = "transformation"
    run["selected"] = selected_preferences(source)
    metrics = None
    if mode == "mock" and mock_summary is not None:
        result = mock_summary(source)
    elif mode == "live" and (openai_client is not None or openai_factory is not None):
        if openai_client is None and openai_factory is not None:
            run["stage"] = "configuration"
            openai_client = openai_factory()
            run["stage"] = "transformation"
        assert openai_client is not None
        try:
            result, metrics = transform(source, openai_client, model=model)
        except TransformError as exc:
            run.update(asdict(exc.metrics))
            raise
        run.update(asdict(metrics))
    else:
        raise CliError("CONFIG_MISSING")

    run["stage"] = "review"
    payload = build_payload(source, result, notion.target)
    confirmed = review_delivery(source, result, payload, notion.target, read=read, display=display)
    if not confirmed:
        run.update(record_outcome(path, run, cancelled=True))
        return
    if mode == "mock":
        run["mock_result"] = result
    run["stage"] = "evidence"
    run.update(prepare_delivery(path, run, source, result, payload, notion.target, metrics=metrics))
    run["stage"] = "reservation"
    attempt = registry.reserve(source, retry=retry)
    run.update(stage="delivery", attempt_id=attempt)
    _deliver(path, run, notion, registry, attempt, source, result, confirmed)


def _run_mock(source: Handover, run: dict) -> None:
    """Exercise the submission flow with synthetic providers and simulated delivery approval."""
    http = Mock(spec_set=["get", "post"])
    properties = {name: {"type": kind} for name, kind in PROPERTY_TYPES}
    properties["Status"]["select"] = {"options": [{"name": STATUS}]}
    http.get.return_value.status_code = 200
    http.get.return_value.json.return_value = {
        "object": "data_source", "id": MOCK_TARGET, "properties": properties,
    }
    original = source.model_dump() == json.loads((EXAMPLES / "three-piece.json").read_bytes())

    def post(url: str, *, data: bytes, **options: object) -> Mock:
        page = json.loads((EXAMPLES / "notion_response_mock.json").read_bytes())
        if not original:
            payload = json.loads(data)
            for name in ("Name", "Design ID", "Content Hash"):
                page["properties"][name].update(payload["properties"][name])
        reply = Mock(status_code=200)
        reply.json.return_value = page
        return reply

    http.post.side_effect = post
    _submit(
        source, run, NotionClient(http, MOCK_TARGET),
        mock_summary=lambda handover: _mock_summary(handover, original),
        read=lambda _: "DELIVER", display=lambda _: None, retry_read=input,
    )


def _execute(args: argparse.Namespace, run: dict) -> bool:
    if args.mode == "check-destination":
        run["stage"] = "configuration"
        token, target = _notion_config()
        run["stage"] = "preflight"
        with Session() as http:
            NotionClient(http, target, token=token).preflight()
        return False

    run["stage"] = "input"
    source = load_handover(args.source)
    if args.mode == "live":
        run["stage"] = "configuration"
        token, target = _notion_config()
        with ExitStack() as stack:
            http = stack.enter_context(Session())
            notion = NotionClient(http, target, token=token, allow_live_write=True)
            _submit(source, run, notion, openai_factory=lambda: _openai_client(stack), read=_read_operator)
        return True
    if args.mode == "mock":
        _run_mock(source, run)
        return True
    run.update(source=source.model_dump(), content_hash=content_hash(source))
    return False


def _report(run: dict, *, saved: bool = False) -> int:
    try:
        path = RUNS / f"{run['run_id']}.json"
        if not saved:
            prepare(path, run)
    except EvidenceError:
        run.update(stage="evidence", outcome="failed", error_code="EVIDENCE_FAILED")

    line = f"mode={run['mode']} stage={run['stage']} outcome={run['outcome']}"
    if run.get("destination_outcome") == "confirmed":
        line += " destination=confirmed"
    if "source" in run:
        line += f" rows={len(run['source']['specifications'])}"
    if run["mode"] == "live" or run["error_code"] == "EVIDENCE_FAILED":
        line += f" run_id={run['run_id']}"
    if run["error_code"]:
        line += f" error={run['error_code']}"
        if run.get("http_status"):
            line += f" HTTP={run['http_status']}"
        print(line, file=sys.stderr)
        delay = run.get("retry_after")
        if type(delay) is int and 0 <= delay <= MAX_RETRY_AFTER:
            print(f"Retry-After {delay} seconds", file=sys.stderr)
        guidance = operator_guidance(run["error_code"], run["stage"],
                                     write_attempted=run["destination_write_attempted"])
        if guidance:
            print(guidance, file=sys.stderr)
        return 2 if run["error_code"] == "CLI_ARGUMENTS" else 1
    print(line)
    return 0


def main(argv: list[str] | None = None) -> int:
    run = new_run("unknown")
    saved = False
    try:
        args = _arguments(argv)
        run["mode"] = args.mode
        saved = _execute(args, run)
        if not saved:
            run["outcome"] = "success"
    except CliError as exc:
        run["error_code"] = str(exc)
    except (InputError, SummaryError, TransformError) as exc:
        run.update(outcome="failed", error_code=exc.code)
    except RegistryError as exc:
        run.update(outcome="failed", error_code=exc.code, http_status=exc.status, retry_after=exc.retry_after)
    except EvidenceError as exc:
        run.update(outcome="failed", error_code=str(exc))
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
