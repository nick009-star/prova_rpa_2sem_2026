from __future__ import annotations

import shutil
import sys
from pathlib import Path

from config.configuracao import carregar_configuracao
from modules.logs import configurar_logs
from modules.lote import processar_lotes
from modules.catalogo import raspar_catalogo
from modules.faturas import processar_faturas
from modules.erp import lancar_erp
from modules.portal import executar_portal
from modules.desktop import lancar_desktop
from modules.email import enviar_email


RAIZ = Path(__file__).resolve().parent.parent


def mascarar(chave: str, valor: object) -> str:
    if any(segredo in chave.lower() for segredo in ("senha", "token", "secret")):
        return "****" if str(valor) else ""
    return str(valor)


def mostrar_config(configura) -> None:
    campos = {
        "BOT_NAME": configura.bot_name,
        "MAX_RETRIES": configura.max_retries,
        "TIMEOUT_SEGUNDOS": configura.timeout_segundos,
        "MODO_PRODUCAO": configura.modo_producao,
        "LIMITE_ALCADA": configura.limite_alcada,
        "LIMITE_MARKETING": configura.limite_marketing,
        "SEU_RA": configura.ra,
        "PORTAL_USUARIO": configura.portal_usuario,
        "PORTAL_SENHA": configura.portal_senha,
        "ERP_TOKEN": configura.erp_token,
        "URL_BASE": configura.url_base,
        "EMAIL_REMETENTE": configura.email_remetente,
        "EMAIL_DESTINATARIO": configura.email_destinatario,
        "SMTP_HOST": configura.smtp_host,
        "SMTP_PORTA": configura.smtp_porta,
        "SMTP_TLS": configura.smtp_tls,
        "SMTP_USUARIO": configura.smtp_usuario,
        "SMTP_SENHA": configura.smtp_senha,
    }
    for chave, valor in campos.items():
        print(f"{chave}={mascarar(chave, valor)} ({type(valor).__name__})")


def executar_comando(comando: str, config, logger, limpar_estado: bool = False) -> int:
    estado = RAIZ / "robo" / "estado"
    if limpar_estado:
        shutil.rmtree(estado, ignore_errors=True)
    try:
        if comando == "config":
            mostrar_config(config)
        elif comando == "lote":
            processar_lotes(RAIZ, config.limite_alcada, config.limite_marketing, logger)
        elif comando == "catalogo":
            raspar_catalogo(RAIZ, config.url_base, config.ra, config.timeout_segundos, logger)
        elif comando == "faturas":
            processar_faturas(RAIZ, config.url_base, config.limite_alcada, config.timeout_segundos, logger)
        elif comando == "erp":
            lancar_erp(RAIZ, config.url_base, config.erp_token, config.timeout_segundos, config.max_retries, logger)
        elif comando == "portal":
            executar_portal(RAIZ, config.url_base, config.portal_usuario, config.portal_senha, config.ra, config.limite_alcada, config.webdriver, config.timeout_segundos, logger)
        elif comando == "desktop":
            lancar_desktop(RAIZ, logger)
        elif comando == "email":
            enviar_email(RAIZ, config.email_remetente, config.email_destinatario, config.smtp_host, config.smtp_porta, config.smtp_tls, config.smtp_usuario, config.smtp_senha, logger)
        elif comando == "tudo":
            processar_lotes(RAIZ, config.limite_alcada, config.limite_marketing, logger)
            raspar_catalogo(RAIZ, config.url_base, config.ra, config.timeout_segundos, logger)
            processar_faturas(RAIZ, config.url_base, config.limite_alcada, config.timeout_segundos, logger)
            lancar_erp(RAIZ, config.url_base, config.erp_token, config.timeout_segundos, config.max_retries, logger)
            executar_portal(RAIZ, config.url_base, config.portal_usuario, config.portal_senha, config.ra, config.limite_alcada, config.webdriver, config.timeout_segundos, logger)
            enviar_email(RAIZ, config.email_remetente, config.email_destinatario, config.smtp_host, config.smtp_porta, config.smtp_tls, config.smtp_usuario, config.smtp_senha, logger)
        else:
            print(f"Comando invalido: {comando}")
            return 2
        return 0
    except KeyboardInterrupt:
        logger.warning("Execucao interrompida pelo usuario")
        return 130
    except Exception as erro:
        logger.error("Falha nao tratada em %s: %s", comando, type(erro).__name__)
        return 1


def menu(config, logger) -> int:
    opcoes = {
        "1": "config", "2": "lote", "3": "desktop", "4": "catalogo",
        "5": "faturas", "6": "erp", "7": "portal", "8": "email", "9": "tudo",
    }
    while True:
        print("\n0 - Sair")
        print("1 - Configuracao")
        print("2 - Lote")
        print("3 - ERP desktop")
        print("4 - Catalogo")
        print("5 - Faturas")
        print("6 - ERP API")
        print("7 - Portal")
        print("8 - Email")
        print("9 - Tudo")
        escolha = input("Opcao: ").strip()
        if escolha == "0":
            return 0
        comando = opcoes.get(escolha)
        if comando:
            executar_comando(comando, config, logger)
        else:
            print("Opcao invalida.")


def main() -> int:
    config = carregar_configuracao(RAIZ)
    logger = configurar_logs(RAIZ / "robo" / "saida")
    if len(sys.argv) == 1:
        return menu(config, logger)
    args = sys.argv[1:]
    comando = args[0]
    limpar_estado = "--limpar-estado" in args
    if limpar_estado and comando != "tudo":
        print("A opcao --limpar-estado somente pode ser usada com tudo")
        return 2
    return executar_comando(comando, config, logger, limpar_estado)


if __name__ == "__main__":
    raise SystemExit(main())
