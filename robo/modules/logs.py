from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def configurar_logs(saida: Path) -> logging.Logger:
    pasta = saida / "logs"
    pasta.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("contafacil")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        formato = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(threadName)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        arquivo = RotatingFileHandler(
            pasta / "robo.log", maxBytes=1024 * 1024, backupCount=3, encoding="utf-8"
        )
        arquivo.setFormatter(formato)
        console = logging.StreamHandler()
        console.setFormatter(formato)
        logger.addHandler(arquivo)
        logger.addHandler(console)
    return logger
