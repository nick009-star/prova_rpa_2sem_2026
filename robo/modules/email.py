from __future__ import annotations

import csv
import logging
import smtplib
from email.message import EmailMessage
from pathlib import Path

import pandas as pd


def enviar_email(
    raiz: Path,
    remetente: str,
    destinatario: str,
    smtp_host: str,
    smtp_porta: int,
    smtp_tls: bool,
    smtp_usuario: str,
    smtp_senha: str,
    logger: logging.Logger,
) -> bool:
    saida = raiz / "robo" / "saida"
    contagem = {"APROVADO": 0, "AUDITORIA": 0, "REJEITADO_CADASTRO": 0, "ERRO_CRITICO": 0, "NAO_PROCESSADO": 0}
    lote = saida / "lote_resultado.csv"
    if lote.exists():
        with lote.open("r", encoding="utf-8", newline="") as fh:
            for linha in csv.DictReader(fh):
                contagem[linha["status"]] = contagem.get(linha["status"], 0) + 1

    relatorio = saida / "relatorio_faturas.xlsx"
    pendentes = 0
    anomalias = 0
    faturas_lancadas = 0
    if relatorio.exists():
        pendentes_df = pd.read_excel(relatorio, sheet_name="pendencias")
        pendentes = len(pendentes_df)
        anomalias = len(pd.read_excel(relatorio, sheet_name="anomalias"))
        lancamentos = saida / "lancamentos_erp.csv"
        if lancamentos.exists():
            lancamentos_df = pd.read_csv(lancamentos).fillna("")
            faturas_lancadas = int(lancamentos_df["status"].isin(["LANCADO", "JA_LANCADO"]).sum())

    catalogo = 0
    catalogo_csv = saida / "catalogo.csv"
    if catalogo_csv.exists():
        catalogo = len(pd.read_csv(catalogo_csv))

    aprovacoes = 0
    portal_csv = saida / "portal_aprovacoes.csv"
    if portal_csv.exists():
        data = pd.read_csv(portal_csv).fillna("")
        aprovacoes = int((data["status"] == "APROVADA").sum())

    mensagem = EmailMessage()
    mensagem["Subject"] = "[RPA ContaFacil] Resumo da execucao"
    mensagem["From"] = remetente
    mensagem["To"] = destinatario
    mensagem.set_content(
        "Resumo da execucao do RPA ContaFacil\n\n"
        f"Pagamentos por status: {contagem}\n"
        f"Faturas lancadas: {faturas_lancadas}\n"
        f"Faturas pendentes: {pendentes}\n"
        f"Faturas com anomalias: {anomalias}\n"
        f"Aprovacoes no portal: {aprovacoes}\n"
        f"Produtos no catalogo: {catalogo}\n"
    )
    if relatorio.exists():
        mensagem.add_attachment(
            relatorio.read_bytes(),
            maintype="application",
            subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename=relatorio.name,
        )
    try:
        with smtplib.SMTP(smtp_host, smtp_porta, timeout=10) as smtp:
            if smtp_tls:
                smtp.starttls()
            if smtp_usuario:
                smtp.login(smtp_usuario, smtp_senha)
            smtp.send_message(mensagem)
        return True
    except (smtplib.SMTPException, OSError) as erro:
        logger.error("Falha ao enviar e-mail: %s", type(erro).__name__)
        return False
