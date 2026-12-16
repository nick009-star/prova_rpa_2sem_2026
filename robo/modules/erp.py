from __future__ import annotations

import csv
import logging
import queue
import threading
import time
from pathlib import Path

import pandas as pd
import requests

from .estado import carregar_estado, salvar_estado


def lancar_erp(
    raiz: Path,
    url_base: str,
    token: str,
    timeout: float,
    max_retries: int,
    logger: logging.Logger,
) -> Path:
    destino = raiz / "robo" / "saida" / "lancamentos_erp.csv"
    estado_caminho = raiz / "robo" / "estado" / "estado.json"
    estado = carregar_estado(estado_caminho)
    estado.setdefault("erp", {})
    relatorio = raiz / "robo" / "saida" / "relatorio_faturas.xlsx"
    if not relatorio.exists():
        logger.error("Relatorio de faturas ausente")
        pd.DataFrame(columns=["numero", "status", "id_erp", "tentativas"]).to_csv(destino, index=False)
        return destino

    faturas = pd.read_excel(relatorio, sheet_name="faturas").fillna("")
    filas: queue.Queue[dict] = queue.Queue()
    resultados: dict[str, dict[str, object]] = {}
    bloqueio = threading.Lock()

    def enviar(linha: dict) -> dict[str, object]:
        numero = str(linha["numero"])
        if numero in estado["erp"]:
            anterior = estado["erp"][numero]
            if anterior.get("status") in ("LANCADO", "JA_LANCADO"):
                return {"numero": numero, "status": "JA_LANCADO", "id_erp": anterior.get("id_erp", ""), "tentativas": 0}
        tentativas = 0
        corpo = {
            "numero": numero,
            "documento": str(linha["documento"]),
            "vencimento": str(linha["vencimento"]),
            "valor_brl": round(float(linha["valor_brl"]), 2),
        }
        while tentativas < max_retries:
            try:
                resposta = requests.post(
                    f"{url_base}/api/erp/lancamentos",
                    json=corpo,
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=timeout,
                )
                tentativas += 1
                if resposta.status_code == 201:
                    dados = resposta.json()
                    resultado = {"numero": numero, "status": "LANCADO", "id_erp": dados.get("id_erp", ""), "tentativas": tentativas}
                elif resposta.status_code == 409:
                    resultado = {"numero": numero, "status": "JA_LANCADO", "id_erp": "", "tentativas": tentativas}
                elif resposta.status_code in (400, 401):
                    resultado = {"numero": numero, "status": "FALHA", "id_erp": "", "tentativas": tentativas}
                    break
                elif resposta.status_code == 503:
                    if tentativas >= max_retries:
                        resultado = {"numero": numero, "status": "FALHA", "id_erp": "", "tentativas": tentativas}
                        break
                    time.sleep(2 ** (tentativas - 1))
                    continue
                else:
                    resultado = {"numero": numero, "status": "FALHA", "id_erp": "", "tentativas": tentativas}
                    break
            except requests.RequestException:
                tentativas += 1
                if tentativas >= max_retries:
                    resultado = {"numero": numero, "status": "FALHA", "id_erp": "", "tentativas": tentativas}
                    break
                time.sleep(2 ** (tentativas - 1))
                continue
            if resultado["status"] in ("LANCADO", "JA_LANCADO"):
                break
        estado["erp"][numero] = resultado
        salvar_estado(estado_caminho, estado)
        logger.info("ERP %s: %s", numero, resultado["status"])
        return resultado

    def trabalhador() -> None:
        while True:
            linha = filas.get()
            if linha is None:
                filas.task_done()
                return
            try:
                resultado = enviar(linha)
                with bloqueio:
                    resultados[str(resultado["numero"])] = resultado
            except Exception as erro:
                logger.error("Falha no worker ERP para %s: %s", linha.get("numero"), type(erro).__name__)
            finally:
                filas.task_done()

    workers = [threading.Thread(target=trabalhador, name=f"erp-{indice}") for indice in range(1, 3)]
    for worker in workers:
        worker.start()
    for _, linha in faturas.iterrows():
        filas.put(linha.to_dict())
    for _ in workers:
        filas.put(None)
    filas.join()
    for worker in workers:
        worker.join()

    linhas = [resultados.get(str(numero), {"numero": str(numero), "status": "FALHA", "id_erp": "", "tentativas": 0}) for numero in faturas["numero"].astype(str)]
    with destino.open("w", encoding="utf-8", newline="") as fh:
        escritor = csv.DictWriter(fh, fieldnames=["numero", "status", "id_erp", "tentativas"], lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(linhas)
    return destino
