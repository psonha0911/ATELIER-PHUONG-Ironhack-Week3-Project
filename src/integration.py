"""CLI configuration, confirmation and reporting for synthetic handovers."""

import argparse
import re
import sys
from collections.abc import Callable
from contextlib import ExitStack
from io import StringIO
from os import getenv
from pathlib import Path

from dotenv import dotenv_values
from openai import DefaultHttpxClient, OpenAI
from requests import Session

from src.confirmation import confirm_privacy, review_delivery
from src.evidence import EvidenceError, new_run, prepare
from src.input_validation import Handover, InputError, load_handover
from src.llm_transform import DEFAULT_MODEL, TransformError
from src.notion_client import FAILED, MAX_RETRY_AFTER, DestinationError, NotionClient
from src.operator_messages import operator_guidance
from src.output_validation import MOCK_TARGET, PayloadError, SummaryError, content_hash, normalize_uuid
from src.registry import RegistryError, RetryApproval
from src.workflow import ROOT, RUNS, Workflow, WorkflowError, mock_providers


EXAMPLES = ROOT / "examples"
CONFIG_PATH = ROOT / ".env"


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


def _retry_approval(error: RegistryError, read: Callable[[str], str]) -> RetryApproval:
    if error.code != FAILED or not error.attempt_id or error.retry_after:
        raise error
    try:
        answer = read(
            f"Previous POST was rejected (HTTP {error.status}). Review the rejection and verify that "
            "no page exists for this design. Type RETRY to attest to both and approve a new attempt: "
        )
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.strip() != "RETRY":
        raise CliError("OPERATOR_CANCELLED") from None
    return RetryApproval(error.attempt_id, reviewed=True, verified_no_page=True, approved=True)


def _submit(source: Handover, run: dict, target: str, *,
            notion_factory: Callable[[ExitStack], NotionClient],
            openai_factory: Callable[[ExitStack], OpenAI] | None = None,
            mock_summary: Callable[[Handover], dict] | None = None,
            read: Callable[[str], str] = input, display: Callable[[str], None] = print,
            retry_read: Callable[[str], str] | None = None) -> None:
    """Adapt interactive approval to the shared workflow."""
    with Workflow(run, target, runs=RUNS) as workflow:
        try:
            inspection = workflow.inspect(source)
        except RegistryError as exc:
            try:
                retry = _retry_approval(exc, retry_read or read)
            except CliError:
                workflow.cancel()
                return
            inspection = workflow.inspect(source, retry=retry)

        privacy = None
        if run["mode"] == "live":
            if not confirm_privacy(source, read=read, display=display):
                workflow.cancel()
                return
            privacy = workflow.approve_privacy(inspection)

        review = workflow.prepare_review(
            privacy=privacy, notion_factory=notion_factory,
            openai_factory=openai_factory, mock_summary=mock_summary,
        )
        if not review_delivery(source, review.result, review.payload, target, read=read, display=display):
            workflow.cancel()
            return
        workflow.deliver(workflow.approve_delivery(review))


def _run_mock(source: Handover, run: dict) -> None:
    notion, summary = mock_providers(source, EXAMPLES)
    _submit(
        source, run, MOCK_TARGET, notion_factory=lambda _: notion,
        mock_summary=summary, read=lambda _: "DELIVER", display=lambda _: None, retry_read=input,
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

        def notion_factory(stack: ExitStack) -> NotionClient:
            http = stack.enter_context(Session())
            return NotionClient(http, target, token=token, allow_live_write=True)

        _submit(source, run, target, notion_factory=notion_factory,
                openai_factory=_openai_client, read=_read_operator)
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
    except (CliError, WorkflowError) as exc:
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
    return _report(run, saved=saved)


if __name__ == "__main__":
    raise SystemExit(main())
