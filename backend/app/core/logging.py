"""Application-wide logging configuration."""
from __future__ import annotations

import logging
import sys
import warnings

_CONFIGURED = False


def configure_logging(level: str = "INFO") -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
    )
    root = logging.getLogger()
    root.setLevel(level)
    root.addHandler(handler)
    # Scikit-learn renames hyper-parameters between releases; the pinned
    # version works, so keep the console readable.
    warnings.filterwarnings("ignore", category=FutureWarning, module=r"sklearn\..*")
    warnings.filterwarnings("ignore", category=UserWarning, module=r"sklearn\..*")
    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    configure_logging()
    return logging.getLogger(name)
