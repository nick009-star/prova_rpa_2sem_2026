from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _ler_env(caminho: Path) -> dict[str, str]:
    valores: dict[str, str] = {}
    if not caminho.exists():
        return valores
    with caminho.open("r", encoding="utf-8") as arquivo:
        for linha in arquivo:
            linha = linha.strip()
            if linha and not linha.startswith("#") and "=" in linha:
                chave, valor = linha.split("=", 1)
                valores[chave.strip()] = valor.strip().strip('"').strip("'")
    return valores


@dataclass(frozen=True)
class Configuracao:
    bot_name: str
    max_retries: int
    timeout_segundos: float
    modo_producao: bool
    limite_alcada: float
    limite_marketing: float
    ra: str
    portal_usuario: str
    portal_senha: str
    erp_token: str
    url_base: str
    email_remetente: str
    email_destinatario: str
    smtp_host: str
    smtp_porta: int
    smtp_tls: bool
    smtp_usuario: str
    smtp_senha: str
    webdriver: str
    raiz: Path


def carregar_configuracao(raiz: Path | None = None) -> Configuracao:
    raiz = (raiz or Path(__file__).resolve().parents[2])
    arquivo_env = _ler_env(raiz / "robo" / ".env")
    ambiente = {**arquivo_env, **os.environ}
    obter = lambda chave, padrao="": ambiente.get(chave, padrao)
    return Configuracao(
        bot_name=obter("BOT_NAME", "ContaFacilBot"),
        max_retries=int(obter("MAX_RETRIES", "3")),
        timeout_segundos=float(obter("TIMEOUT_SEGUNDOS", "10")),
        modo_producao=obter("MODO_PRODUCAO", "false").lower() == "true",
        limite_alcada=float(obter("LIMITE_ALCADA", "10000.00")),
        limite_marketing=float(obter("LIMITE_MARKETING", "5000.00")),
        ra=obter("SEU_RA", "6326117"),
        portal_usuario=obter("PORTAL_USUARIO", "robo.contas"),
        portal_senha=obter("PORTAL_SENHA", "Rpa@2026"),
        erp_token=obter("ERP_TOKEN", "tk-contafacil-2026"),
        url_base=obter("URL_BASE", "http://localhost:8000"),
        email_remetente=obter("EMAIL_REMETENTE", "rpa@contafacil.local"),
        email_destinatario=obter("EMAIL_DESTINATARIO", "gestor@contafacil.local"),
        smtp_host=obter("SMTP_HOST", "localhost"),
        smtp_porta=int(obter("SMTP_PORTA", "1025")),
        smtp_tls=obter("SMTP_TLS", "false").lower() == "true",
        smtp_usuario=obter("SMTP_USUARIO", ""),
        smtp_senha=obter("SMTP_SENHA", ""),
        webdriver=obter("WEBDRIVER", "chrome"),
        raiz=raiz,
    )
