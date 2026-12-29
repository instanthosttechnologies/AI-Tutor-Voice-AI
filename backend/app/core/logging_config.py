import logging
from pathlib import Path
from app.core.config import settings


def configure_logging() -> logging.Logger:
    log_dir = Path(settings.LOG_DIR)
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "jai_ai_tutor.log"

    root = logging.getLogger()
    if root.handlers:
        return logging.getLogger("jai_ai_tutor")

    level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
    fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(fmt)

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(fmt)

    root.setLevel(level)
    root.addHandler(stream_handler)
    root.addHandler(file_handler)
    return logging.getLogger("jai_ai_tutor")
