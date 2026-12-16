"""Central logging setup. Never log passwords, tokens or cookies."""
import logging
import re

_SENSITIVE = re.compile(r"(password|token|secret|cookie|authorization|api[_-]?key)=([^&\s]+)", re.IGNORECASE)
_TELEGRAM_TOKEN = re.compile(r"/bot\d+:[A-Za-z0-9_-]+")
_API_KEY = re.compile(r"sk-ant-[A-Za-z0-9_-]+")
_WHATNOT_TOKEN = re.compile(r"wn_(pat|access)_tk_[A-Za-z0-9_-]+")


def redact(text: str) -> str:
    text = _SENSITIVE.sub(r"\1=***", text)
    text = _TELEGRAM_TOKEN.sub("/bot***", text)
    text = _WHATNOT_TOKEN.sub(r"wn_\1_tk_***", text)
    return _API_KEY.sub("sk-ant-***", text)


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()   # merge args first, so values inside args are redacted too
        except Exception:
            return True
        record.msg, record.args = redact(message), None
        return True


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
    handler.addFilter(RedactingFilter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
    logging.getLogger("httpx").setLevel(logging.WARNING)   # request URLs can contain tokens
