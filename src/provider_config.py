"""Server-side settings and client factories shared by CLI and GUI."""

import re
from contextlib import ExitStack
from io import StringIO
from os import getenv

from dotenv import dotenv_values
from openai import DefaultHttpxClient, OpenAI
from requests import Session

from src.llm_transform import DEFAULT_MODEL
from src.notion_client import NotionClient
from src.output_validation import MOCK_TARGET, PayloadError, normalize_uuid
from src.workflow import ROOT


CONFIG_PATH = ROOT / ".env"


class ConfigError(Exception):
    """Report a stable settings error without including private values."""


def gui_live_enabled() -> bool:
    """Require a process-level opt-in in addition to the browser selection."""
    return getenv("ATELIER_GUI_LIVE") == "1"


def notion_client(stack: ExitStack, token: str, target: str, *, allow_live_write: bool = False) -> NotionClient:
    http = stack.enter_context(Session())
    return NotionClient(http, target, token=token, allow_live_write=allow_live_write)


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
            raise ConfigError("CONFIG_INVALID") from None
        values = {key: values[key] or local.get(key) for key in keys}
    return {key: (values[key] or "").strip() for key in keys}


def notion_config() -> tuple[str, str]:
    settings = _settings("NOTION_TOKEN", "NOTION_DATA_SOURCE_ID")
    token, target = settings["NOTION_TOKEN"], settings["NOTION_DATA_SOURCE_ID"]
    if not token or not target:
        raise ConfigError("CONFIG_MISSING")
    try:
        target = normalize_uuid(target)
    except PayloadError:
        raise ConfigError("CONFIG_INVALID") from None
    if target == MOCK_TARGET or not token.isascii() or not token.isprintable():
        raise ConfigError("CONFIG_INVALID")
    return token, target


def openai_client(stack: ExitStack) -> OpenAI:
    config = _settings("OPENAI_API_KEY", "OPENAI_MODEL")
    key = config["OPENAI_API_KEY"]
    if not key:
        raise ConfigError("CONFIG_MISSING")
    if (not key.isascii() or not key.isprintable()
            or (config["OPENAI_MODEL"] or DEFAULT_MODEL) != DEFAULT_MODEL
            or getenv("OPENAI_CUSTOM_HEADERS")):
        raise ConfigError("CONFIG_INVALID")
    http = stack.enter_context(DefaultHttpxClient(trust_env=False, follow_redirects=False))
    return OpenAI(api_key=key, base_url="https://api.openai.com/v1", http_client=http,
                  timeout=30, max_retries=0)
