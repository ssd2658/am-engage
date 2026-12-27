"""JSON stdout + rotating file logs with secret redaction and request_id."""

from __future__ import annotations

import json
import logging
import os
import re
import sys
from contextvars import ContextVar
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from typing import Any

SERVICE_NAME = os.getenv("APP_NAME") or "am-engage"
LOG_FILE = os.getenv("LOG_FILE") or "logs/am-engage-agent.jsonl"

request_id_var: ContextVar[str] = ContextVar("engage_request_id", default="")


def bind_request_id(request_id: str | None) -> None:
    request_id_var.set(str(request_id or ""))


_REDACT_PATTERNS = (
    (re.compile(r"(Authorization:\s*Bearer\s+)\S+", re.I), r"\1[REDACTED]"),
    (re.compile(r"(LINKEDIN_\w*TOKEN[=:]\s*)\S+", re.I), r"\1[REDACTED]"),
    (re.compile(r"(LINKEDIN_\w*SECRET[=:]\s*)\S+", re.I), r"\1[REDACTED]"),
)


def redact_message(msg: str) -> str:
    out = msg
    for pattern, repl in _REDACT_PATTERNS:
        out = pattern.sub(repl, out)
    return out


class RequestContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.service = SERVICE_NAME  # type: ignore[attr-defined]
        record.request_id = getattr(record, "request_id", None) or request_id_var.get() or ""  # type: ignore[attr-defined]
        if record.getMessage():
            record.msg = redact_message(str(record.msg))  # type: ignore[attr-defined]
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "service": getattr(record, "service", SERVICE_NAME),
            "request_id": getattr(record, "request_id", "") or "",
            "logger": record.name,
            "msg": redact_message(record.getMessage()),
        }
        for key in (
            "route",
            "mcp_tool",
            "ownerSub",
            "jobId",
            "quota_remaining",
            "duration_ms",
        ):
            if hasattr(record, key):
                val = getattr(record, key)
                if val is not None and val != "":
                    payload[key] = val
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(*, force: bool = False) -> None:
    root = logging.getLogger()
    if root.handlers and not force:
        return

    level_name = (os.getenv("LOG_LEVEL") or "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)

    filt = RequestContextFilter()
    stdout = logging.StreamHandler(sys.stdout)
    stdout.addFilter(filt)
    stdout.setFormatter(JsonFormatter())

    root.handlers.clear()
    root.addHandler(stdout)
    root.setLevel(level)

    log_path = LOG_FILE
    log_dir = os.path.dirname(log_path)
    try:
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_path, maxBytes=10 * 1024 * 1024, backupCount=10, encoding="utf-8"
        )
        file_handler.addFilter(filt)
        file_handler.setFormatter(JsonFormatter())
        root.addHandler(file_handler)
    except OSError:
        fallback = "/tmp/am-engage/am-engage-agent.jsonl"
        if log_path != fallback:
            try:
                os.makedirs(os.path.dirname(fallback), exist_ok=True)
                file_handler = RotatingFileHandler(
                    fallback, maxBytes=10 * 1024 * 1024, backupCount=10, encoding="utf-8"
                )
                file_handler.addFilter(filt)
                file_handler.setFormatter(JsonFormatter())
                root.addHandler(file_handler)
            except OSError:
                pass


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
