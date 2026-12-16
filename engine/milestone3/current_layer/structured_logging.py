from __future__ import annotations
import json, logging, sys, time
from typing import Any, Mapping

class JsonEventFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        event = getattr(record, 'event', record.getMessage())
        payload = getattr(record, 'payload', {})
        obj = {
            'ts_utc': time.time(),
            'level': record.levelname,
            'logger': record.name,
            'event': event,
            'message': record.getMessage(),
            'payload': payload if isinstance(payload, Mapping) else {'value': str(payload)},
        }
        return json.dumps(obj, sort_keys=True, default=str)

def get_structured_logger(name: str = 'neowave') -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(JsonEventFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger

def log_event(logger: logging.Logger, level: int, event: str, payload: Mapping[str, Any] | None = None, message: str = '') -> None:
    logger.log(level, message or event, extra={'event': event, 'payload': dict(payload or {})})
