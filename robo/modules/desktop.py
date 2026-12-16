from __future__ import annotations

import csv
import logging
import time
from pathlib import Path

import pyautogui

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.15


def lancar_desktop(raiz: Path, logger: logging.Logger) -> int:
    lote = raiz / "robo" / "saida" / "lote_resultado.csv"
    evidencias = raiz / "robo" / "saida" / "evidencias"
    evidencias.mkdir(parents=True, exist_ok=True)
    if not lote.exists():
        logger.error("lote_resultado.csv ausente")
        return 0
    with lote.open("r", encoding="utf-8", newline="") as fh:
        aprovados = [linha for linha in csv.DictReader(fh) if linha["status"] == "APROVADO"]
    if not aprovados:
        logger.info("Nenhum pagamento aprovado para lancamento")
        return 0

    try:
        janela = pyautogui.getWindowsWithTitle("ERP Legado - Contas a Pagar")
    except Exception:
        janela = []
    if not janela:
        logger.error("Janela ERP Legado nao encontrada")
        return 0
    janela[0].activate()
    time.sleep(0.5)
    pyautogui.screenshot(str(evidencias / "antes_primeiro_lancamento.png"))

    lancados = 0
    for item in aprovados:
        try:
            pyautogui.write(item["id_pagamento"], interval=0.03)
            pyautogui.press("tab")
            pyautogui.write(item["cnpj"], interval=0.03)
            pyautogui.press("tab")
            pyautogui.write(item["valor"].replace(".", ","), interval=0.03)
            pyautogui.press("tab")
            pyautogui.write(item["vencimento"], interval=0.03)
            pyautogui.press("enter")
            time.sleep(0.25)
            lancados += 1
        except pyautogui.FailSafeException:
            logger.error("Failsafe do PyAutoGUI acionado")
            break
        except Exception as erro:
            logger.error("Falha ao lancar %s: %s", item["id_pagamento"], type(erro).__name__)
            pyautogui.press("enter")
    pyautogui.screenshot(str(evidencias / "depois_ultimo_lancamento.png"))
    logger.info("Lancamentos desktop concluidos: %d", lancados)
    return lancados
