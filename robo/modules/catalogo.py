from __future__ import annotations

import csv
import logging
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib import robotparser

import requests
from bs4 import BeautifulSoup


def _valor(texto: str) -> float:
    return float(texto.replace("R$", "").strip().replace(".", "").replace(",", "."))


def raspar_catalogo(
    raiz: Path, url_base: str, ra: str, timeout: float, logger: logging.Logger
) -> Path:
    destino = raiz / "robo" / "saida" / "catalogo.csv"
    destino.parent.mkdir(parents=True, exist_ok=True)
    robots = robotparser.RobotFileParser()
    robots.set_url(urljoin(url_base, "/robots.txt"))
    robots.read()
    user_agent = f"ContaFacilBot/1.0 (RA {ra})"
    atraso = float(robots.crawl_delay(user_agent) or robots.crawl_delay("*") or 0)
    produtos: list[dict[str, str]] = []
    pagina = urljoin(url_base, "/catalogo/")
    visitadas: set[str] = set()

    while pagina and pagina not in visitadas:
        if not robots.can_fetch(user_agent, pagina):
            logger.warning("Acesso bloqueado pelo robots.txt: %s", urlparse(pagina).path)
            break
        visitadas.add(pagina)
        try:
            resposta = requests.get(pagina, headers={"User-Agent": user_agent}, timeout=timeout)
            resposta.raise_for_status()
            sopa = BeautifulSoup(resposta.text, "html.parser")
            for card in sopa.select("article.produto-card"):
                promocional = card.select_one(".preco--promocional")
                regular = card.select_one(".preco--regular")
                preco_node = promocional or regular
                nome = " ".join(card.select_one(".produto-nome").get_text(" ", strip=True).split())
                produtos.append({
                    "sku": card.select_one(".sku").get_text(strip=True),
                    "nome": nome,
                    "fornecedor": " ".join(card.select_one(".fornecedor").get_text(" ", strip=True).split()),
                    "preco": f"{_valor(preco_node.get_text(strip=True)):.2f}",
                    "em_promocao": "sim" if promocional else "nao",
                })
            proxima = sopa.select_one("a.proxima")
            pagina = urljoin(pagina, proxima["href"]) if proxima else ""
        except requests.RequestException as erro:
            logger.error("Erro ao raspar catalogo em %s: %s", pagina, type(erro).__name__)
            break
        if pagina:
            time.sleep(atraso)

    produtos.sort(key=lambda item: item["sku"])
    with destino.open("w", encoding="utf-8", newline="") as fh:
        escritor = csv.DictWriter(fh, fieldnames=["sku", "nome", "fornecedor", "preco", "em_promocao"], lineterminator="\n")
        escritor.writeheader()
        escritor.writerows(produtos)
    return destino
