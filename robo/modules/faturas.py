from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime
from pathlib import Path

import aiohttp
import pandas as pd
from pypdf import PdfReader

from .lote import normalizar_valor, normalizar_data, mascarar_cnpj


def _extrair(texto: str, padrao: str) -> str:
    resultado = re.search(padrao, texto, flags=re.IGNORECASE)
    return resultado.group(1).strip() if resultado else ""


def extrair_fatura(texto: str) -> dict[str, str]:
    numero = _extrair(texto, r"(?:Numero|Doc No\.|Invoice number)\s*:?\s*(NF-\d{4}-\d{4})")
    documento = _extrair(texto, r"(?:CNPJ|Supplier ID|Tax ID)\s*:?\s*(\d[\d.\-/ ]{8,18}\d)")
    if not documento:
        documento = _extrair(texto, r"\b(\d{9})\b")
    emissao = _extrair(texto, r"(?:Emissao|Issue date|Date)\s*:?\s*(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})")
    vencimento = _extrair(texto, r"(?:Vencimento|Due(?: date)?|Due)\s*:?\s*(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})")
    email = _extrair(texto, r"(?:E-mail[^:\n]*|Billing contact|Contato)\s*:?\s*([A-Za-z0-9_.+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})")
    if not email:
        email = _extrair(texto, r"\b([A-Za-z0-9_.+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")

    valor_match = re.search(r"R\$\s*[\d.,]+", texto, flags=re.IGNORECASE)
    if not valor_match:
        valor_match = re.search(
            r"Total:\s*(?:USD|EUR)\s*[\d.,]+|Total:\s*[\d.,]+",
            texto,
            flags=re.IGNORECASE,
        )
    valor_original = valor_match.group(0).strip() if valor_match else ""
    moeda = "USD" if re.search(r"\bUSD\b", valor_original, re.I) else "EUR" if re.search(r"\bEUR\b", valor_original, re.I) else "BRL"
    valor_limpo = re.sub(r"(?:R\$|Total:|USD|EUR)", "", valor_original, flags=re.I).strip()
    return {
        "numero": numero,
        "documento": documento,
        "emissao": normalizar_data(emissao),
        "vencimento": normalizar_data(vencimento),
        "valor_original_texto": valor_limpo,
        "email_contato": email,
        "moeda": moeda,
    }


def processar_faturas(
    raiz: Path,
    url_base: str,
    limite_alcada: float,
    timeout: float,
    logger: logging.Logger,
) -> Path:
    saida = raiz / "robo" / "saida"
    saida.mkdir(parents=True, exist_ok=True)
    destino = saida / "relatorio_faturas.xlsx"
    cadastro = pd.read_excel(raiz / "dados" / "fornecedores.xlsx")
    cadastro["documento_limpo"] = cadastro["documento"].astype(str).str.replace(r"\D", "", regex=True)
    fornecedores = cadastro.set_index("documento_limpo").to_dict("index")

    async def buscar_cotacao(moeda: str) -> float:
        if moeda == "BRL":
            return 1.0
        async with aiohttp.ClientSession() as sessao:
            async with sessao.get(f"{url_base}/api/cotacao/{moeda}-BRL", timeout=timeout) as resposta:
                resposta.raise_for_status()
                dados = await resposta.json()
                return float(dados[f"{moeda}BRL"]["bid"])

    async def cotacoes():
        resultados = await asyncio.gather(buscar_cotacao("USD"), buscar_cotacao("EUR"))
        return {"USD": resultados[0], "EUR": resultados[1]}

    inicio = __import__("time").perf_counter()
    cotacoes_moedas = asyncio.run(cotacoes()) if str(url_base) else {"USD": 1.0, "EUR": 1.0}
    logger.info("Cotacoes obtidas em %.2f segundos", __import__("time").perf_counter() - inicio)
    cotacoes_moedas["BRL"] = 1.0

    faturas: list[dict] = []
    pendencias: list[dict[str, str]] = []
    anomalias: list[dict[str, str]] = []
    arquivos_lidos: dict[str, dict] = {}

    for arquivo in sorted((raiz / "dados" / "faturas").glob("*.pdf")):
        try:
            leitor = PdfReader(str(arquivo))
            texto = "\n".join(pagina.extract_text() or "" for pagina in leitor.pages)
            dados = extrair_fatura(texto)
            arquivo_dados = {"arquivo": arquivo.name, **dados}
        except Exception as erro:
            pendencias.append({"arquivo": arquivo.name, "motivo": "ARQUIVO_ILEGIVEL"})
            logger.error("PDF ilegivel %s: %s", arquivo.name, type(erro).__name__)
            continue

        campos_obrigatorios = ("numero", "documento", "emissao", "vencimento", "valor_original_texto")
        campo_faltante = next((campo for campo in campos_obrigatorios if not dados[campo]), "")
        if campo_faltante:
            pendencias.append({"arquivo": arquivo.name, "motivo": f"CAMPO_AUSENTE:{campo_faltante}"})
            continue

        documento_limpo = re.sub(r"\D", "", dados["documento"])
        fornecedor = fornecedores.get(documento_limpo)
        if not fornecedor:
            pendencias.append({"arquivo": arquivo.name, "motivo": "FORNECEDOR_NAO_CADASTRADO"})
            continue

        valor_original = normalizar_valor(dados["valor_original_texto"])
        if valor_original is None:
            pendencias.append({"arquivo": arquivo.name, "motivo": "CAMPO_AUSENTE:valor_original"})
            continue
        moeda = dados["moeda"]
        cotacao = cotacoes_moedas[moeda]
        valor_brl = round(valor_original * cotacao, 2)
        documento_saida = mascarar_cnpj(documento_limpo) if len(documento_limpo) == 14 else documento_limpo
        linha = {
            "arquivo": arquivo.name,
            "numero": dados["numero"],
            "documento": documento_saida,
            "razao_social": fornecedor["razao_social"],
            "categoria": fornecedor["categoria"],
            "emissao": dados["emissao"],
            "vencimento": dados["vencimento"],
            "moeda": moeda,
            "valor_original": f"{valor_original:.2f}",
            "cotacao": f"{cotacao:.4f}",
            "valor_brl": f"{valor_brl:.2f}",
            "email_contato": dados["email_contato"],
        }
        faturas.append(linha)
        arquivos_lidos[arquivo.name] = linha

        try:
            emissao = datetime.strptime(dados["emissao"], "%d/%m/%Y")
            vencimento = datetime.strptime(dados["vencimento"], "%d/%m/%Y")
            if vencimento < emissao:
                anomalias.append({"arquivo": arquivo.name, "tipo": "VENCIMENTO_ANTES_EMISSAO", "detalhe": "Vencimento anterior a emissao"})
        except ValueError:
            pass
        if valor_brl > limite_alcada:
            anomalias.append({"arquivo": arquivo.name, "tipo": "VALOR_ACIMA_ALCADA", "detalhe": f"Valor BRL acima de {limite_alcada:.2f}"})

    numeros: dict[str, list[str]] = {}
    for linha in faturas:
        numeros.setdefault(linha["numero"], []).append(linha["arquivo"])
    for arquivos in numeros.values():
        if len(arquivos) > 1:
            for nome in arquivos:
                anomalias.append({"arquivo": nome, "tipo": "NUMERO_DUPLICADO", "detalhe": "Numero repetido em mais de um PDF"})

    faturas.sort(key=lambda item: item["numero"])
    pendencias.sort(key=lambda item: item["arquivo"])
    anomalias.sort(key=lambda item: (item["arquivo"], item["tipo"]))
    resumo = (
        pd.DataFrame(faturas).groupby("razao_social", as_index=False)
        .agg(qtd_faturas=("numero", "size"), total_brl=("valor_brl", lambda s: sum(float(v) for v in s)))
        if faturas else pd.DataFrame(columns=["razao_social", "qtd_faturas", "total_brl"])
    )
    resumo = resumo.sort_values("total_brl", ascending=False)

    with pd.ExcelWriter(destino, engine="openpyxl") as escritor:
        pd.DataFrame(faturas, columns=["arquivo","numero","documento","razao_social","categoria","emissao","vencimento","moeda","valor_original","cotacao","valor_brl","email_contato"]).to_excel(escritor, sheet_name="faturas", index=False)
        pd.DataFrame(pendencias, columns=["arquivo", "motivo"]).to_excel(escritor, sheet_name="pendencias", index=False)
        resumo.to_excel(escritor, sheet_name="resumo_fornecedor", index=False)
        pd.DataFrame(anomalias, columns=["arquivo", "tipo", "detalhe"]).to_excel(escritor, sheet_name="anomalias", index=False)
    return destino
