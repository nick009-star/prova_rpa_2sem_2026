from __future__ import annotations

import csv
import logging
import re
from datetime import datetime
from pathlib import Path

import pandas as pd


def normalizar_valor(valor: str) -> float | None:
    texto = str(valor).strip().replace("R$", "").replace(" ", "")
    if not texto:
        return None
    try:
        if "," in texto and "." in texto:
            if texto.rfind(".") > texto.rfind(","):
                texto = texto.replace(",", "")
            else:
                texto = texto.replace(".", "").replace(",", ".")
        elif "," in texto:
            texto = texto.replace(".", "").replace(",", ".")
        elif not re.fullmatch(r"-?\d+(?:\.\d+)?", texto):
            return None
        resultado = float(texto)
        return round(resultado, 2)
    except (ValueError, OverflowError):
        return None


def validar_cnpj(cnpj: str) -> bool:
    digitos = re.sub(r"\D", "", str(cnpj).strip())
    if len(digitos) != 14 or len(set(digitos)) == 1:
        return False
    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    pesos2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2, 9]
    soma1 = sum(int(digito) * peso for digito, peso in zip(digitos[:12], pesos1))
    digito1 = 0 if (11 - soma1 % 11) in (10, 11) else 11 - soma1 % 11
    soma2 = sum(int(digito) * peso for digito, peso in zip(digitos[:12] + str(digito1), pesos2))
    digito2 = 0 if (11 - soma2 % 11) in (10, 11) else 11 - soma2 % 11
    return digitos[-2:] == f"{digito1}{digito2}"


def mascarar_cnpj(cnpj: str) -> str:
    d = re.sub(r"\D", "", cnpj)
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}" if len(d) == 14 else cnpj


def normalizar_data(data: str) -> str:
    texto = str(data).strip()
    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto, formato).strftime("%d/%m/%Y")
        except ValueError:
            continue
    return ""


def decidir_status(
    valor: float | None,
    cnpj_valido: bool,
    categoria: str,
    limite_alcada: float,
    limite_marketing: float,
) -> str:
    if valor is None or valor <= 0:
        return "ERRO_CRITICO"
    if not cnpj_valido:
        return "REJEITADO_CADASTRO"
    if valor > limite_alcada:
        return "AUDITORIA"
    if categoria == "Marketing" and valor > limite_marketing:
        return "AUDITORIA"
    return "APROVADO"


def processar_lotes(
    raiz: Path, limite_alcada: float, limite_marketing: float, logger: logging.Logger
) -> Path:
    saida = raiz / "robo" / "saida"
    saida.mkdir(parents=True, exist_ok=True)
    destino = saida / "lote_resultado.csv"
    cadastro = pd.read_excel(raiz / "dados" / "fornecedores.xlsx")
    cadastro["cnpj_limpo"] = cadastro["documento"].astype(str).str.replace(r"\D", "", regex=True)
    categorias = dict(zip(cadastro["cnpj_limpo"], cadastro["categoria"]))
    linhas_saida: list[dict[str, str]] = []

    for arquivo in sorted((raiz / "dados" / "lotes").glob("lote_*.csv")):
        lote = arquivo.stem
        lote_interrompido = False
        try:
            with arquivo.open("r", encoding="utf-8", newline="") as fh:
                for linha in csv.DictReader(fh, delimiter=";"):
                    linha = {chave: str(valor).strip() if valor is not None else "" for chave, valor in linha.items()}
                    id_pagamento = linha["id_pagamento"]
                    cnpj_original = linha["cnpj_fornecedor"]
                    valor_original = linha["valor"]
                    vencimento_original = linha["vencimento"]
                    valor = normalizar_valor(valor_original)

                    if lote_interrompido:
                        linhas_saida.append({"lote": lote, "id_pagamento": id_pagamento, "cnpj": "", "valor": "", "vencimento": "", "status": "NAO_PROCESSADO"})
                        continue

                    if valor is None or valor <= 0:
                        status = "ERRO_CRITICO"
                        linhas_saida.append({"lote": lote, "id_pagamento": id_pagamento, "cnpj": "", "valor": "", "vencimento": "", "status": status})
                        logger.error("Falha critica no lote %s, registro %s", lote, id_pagamento)
                        lote_interrompido = True
                        continue

                    cnpj_valido = validar_cnpj(cnpj_original)
                    cnpj_limpo = re.sub(r"\D", "", cnpj_original)
                    categoria = categorias.get(cnpj_limpo, "")
                    status = decidir_status(valor, cnpj_valido, categoria, limite_alcada, limite_marketing)

                    if status == "REJEITADO_CADASTRO":
                        cnpj_saida = cnpj_original
                        logger.warning("CNPJ rejeitado no registro %s", id_pagamento)
                    elif cnpj_valido:
                        cnpj_saida = mascarar_cnpj(cnpj_original)
                        if status == "AUDITORIA":
                            logger.warning("Registro %s enviado para auditoria", id_pagamento)
                        else:
                            logger.info("Registro %s processado com status %s", id_pagamento, status)
                    else:
                        cnpj_saida = cnpj_original

                    linhas_saida.append({
                        "lote": lote,
                        "id_pagamento": id_pagamento,
                        "cnpj": cnpj_saida,
                        "valor": f"{valor:.2f}",
                        "vencimento": normalizar_data(vencimento_original),
                        "status": status,
                    })

                    if status == "ERRO_CRITICO":
                        continue
        except (OSError, csv.Error, pd.errors.ParserError) as erro:
            logger.error("Erro ao abrir lote %s: %s", lote, type(erro).__name__)
        finally:
            logger.info("Fim da tentativa do lote %s", lote)

    with destino.open("w", encoding="utf-8", newline="") as fh:
        escritor = csv.DictWriter(
            fh,
            fieldnames=["lote", "id_pagamento", "cnpj", "valor", "vencimento", "status"],
            lineterminator="\n",
        )
        escritor.writeheader()
        escritor.writerows(linhas_saida)
    return destino
