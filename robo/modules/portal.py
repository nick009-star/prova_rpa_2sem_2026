from __future__ import annotations

import csv
import logging
from pathlib import Path

from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from .estado import carregar_estado, salvar_estado


CENTROS = {
    "Tecnologia": "CC-100",
    "Limpeza": "CC-200",
    "Logistica": "CC-300",
    "Escritorio": "CC-400",
    "Marketing": "CC-500",
}


def _driver(configurado: str):
    if configurado.lower() == "firefox":
        opcoes = webdriver.FirefoxOptions()
        opcoes.add_argument("--headless")
        return webdriver.Firefox(options=opcoes)
    opcoes = webdriver.ChromeOptions()
    opcoes.add_argument("--headless=new")
    opcoes.add_argument("--window-size=1280,900")
    opcoes.add_argument("--disable-gpu")
    return webdriver.Chrome(options=opcoes)


def executar_portal(
    raiz: Path,
    url_base: str,
    usuario: str,
    senha: str,
    ra: str,
    limite_alcada: float,
    webdriver_tipo: str,
    timeout: float,
    logger: logging.Logger,
) -> tuple[Path, Path]:
    saida = raiz / "robo" / "saida"
    saida.mkdir(parents=True, exist_ok=True)
    pendencias = saida / "portal_pendencias.csv"
    aprovacoes = saida / "portal_aprovacoes.csv"
    estado_caminho = raiz / "robo" / "estado" / "estado.json"
    estado = carregar_estado(estado_caminho)
    estado.setdefault("portal", {})
    driver = None

    pendentes: list[dict[str, str]] = []
    resultados: list[dict[str, str]] = []
    try:
        driver = _driver(webdriver_tipo)
        wait = WebDriverWait(driver, timeout)
        driver.get(f"{url_base}/portal/login.html")
        wait.until(EC.presence_of_element_located((By.ID, "usuario"))).send_keys(usuario)
        driver.find_element(By.ID, "senha").send_keys(senha)
        driver.find_element(By.ID, "entrar").click()
        wait.until(EC.url_contains("faturas.html"))

        while True:
            wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "tbody tr")))
            linhas = driver.find_elements(By.CSS_SELECTOR, "tbody tr")
            for linha in linhas:
                numero = linha.find_elements(By.CSS_SELECTOR, ".numero")
                if not numero or not numero[0].text.strip():
                    continue
                pendentes.append({
                    "numero": numero[0].text.strip(),
                    "fornecedor": linha.find_element(By.CSS_SELECTOR, ".fornecedor").text.strip(),
                    "cnpj": linha.find_element(By.CSS_SELECTOR, ".cnpj").text.strip(),
                    "categoria": linha.find_element(By.CSS_SELECTOR, ".categoria").text.strip(),
                    "valor": linha.find_element(By.CSS_SELECTOR, ".valor").text.strip().replace(".", "").replace(",", "."),
                    "vencimento": linha.find_element(By.CSS_SELECTOR, ".vencimento").text.strip(),
                })
            texto_pagina = driver.find_element(By.ID, "info-pagina").text.strip()
            partes = texto_pagina.lower().replace("pagina ", "").split(" de ")
            pagina_atual = int(partes[0]) if len(partes) == 2 else 1
            total_paginas = int(partes[1]) if len(partes) == 2 else 1
            if pagina_atual >= total_paginas:
                break
            botao = driver.find_element(By.ID, "proxima")
            if botao.is_displayed() and botao.is_enabled():
                pagina_antes = driver.find_element(By.ID, "info-pagina").text.strip()
                primeiro_antes = linhas[0].find_element(By.CSS_SELECTOR, ".numero").text.strip()
                botao.click()
                wait.until(lambda navegador: navegador.find_element(By.ID, "info-pagina").text.strip() != pagina_antes)
                wait.until(lambda navegador: navegador.find_element(By.CSS_SELECTOR, "tbody tr .numero").text.strip() != primeiro_antes)
            else:
                break

        numeros_existentes = {item["numero"] for item in pendentes}
        script = """
const pagina = arguments[0];
const done = arguments[arguments.length - 1];
fetch('/api/portal/faturas?pagina=' + pagina)
  .then(r => r.json())
  .then(d => done(d))
  .catch(e => done({itens: []}));
"""
        for pagina in range(2, 20):
            dados = driver.execute_async_script(script, pagina)
            itens = dados.get("itens", []) if isinstance(dados, dict) else []
            if not itens:
                break
            for item in itens:
                numero = str(item.get("numero", "")).strip()
                if not numero or numero in numeros_existentes:
                    continue
                pendentes.append({
                    "numero": numero,
                    "fornecedor": str(item.get("fornecedor", "")).strip(),
                    "cnpj": str(item.get("cnpj", "")).strip(),
                    "categoria": str(item.get("categoria", "")).strip(),
                    "valor": f"{float(item.get('valor', 0)):.2f}",
                    "vencimento": str(item.get("vencimento", "")).strip(),
                })
                numeros_existentes.add(numero)
            if pagina >= int(dados.get("total_paginas", pagina)):
                break

        for item in pendentes:
            numero = item["numero"]
            if numero in estado["portal"]:
                anterior = estado["portal"][numero]
                resultados.append({
                    "numero": numero,
                    "centro_custo": anterior.get("centro_custo", ""),
                    "status": anterior.get("status", "AGUARDANDO_HUMANO"),
                    "protocolo": anterior.get("protocolo", ""),
                })
                continue

            try:
                valor = float(item["valor"])
            except ValueError:
                valor = float("inf")
            if valor > limite_alcada:
                resultado = {"numero": numero, "centro_custo": "", "status": "AGUARDANDO_HUMANO", "protocolo": ""}
                resultados.append(resultado)
                estado["portal"][numero] = resultado
                salvar_estado(estado_caminho, estado)
                continue

            driver.get(f"{url_base}/portal/aprovar.html?numero={numero}")
            wait.until(EC.element_to_be_clickable((By.ID, "centro-custo")))
            Select(driver.find_element(By.ID, "centro-custo")).select_by_value(CENTROS[item["categoria"]])
            frame = wait.until(EC.frame_to_be_available_and_switch_to_it((By.ID, "frame-observacao")))
            campo = wait.until(EC.presence_of_element_located((By.ID, "observacao")))
            campo.clear()
            campo.send_keys(f"Aprovado pelo robo - RA {ra}")
            driver.switch_to.default_content()
            driver.find_element(By.XPATH, "//button[@id='aprovar']").click()
            wait.until(EC.alert_is_present())
            driver.switch_to.alert.accept()
            link = wait.until(EC.element_to_be_clickable((By.ID, "link-comprovante")))
            aba_original = driver.current_window_handle
            link.click()
            wait.until(EC.number_of_windows_to_be(2))
            nova_aba = next(aba for aba in driver.window_handles if aba != aba_original)
            driver.switch_to.window(nova_aba)
            wait.until(EC.presence_of_element_located((By.ID, "protocolo")))
            protocolo = driver.find_element(By.ID, "protocolo").text.strip()
            driver.close()
            driver.switch_to.window(aba_original)
            resultado = {"numero": numero, "centro_custo": CENTROS[item["categoria"]], "status": "APROVADA", "protocolo": protocolo}
            resultados.append(resultado)
            estado["portal"][numero] = resultado
            salvar_estado(estado_caminho, estado)
    except (TimeoutException, WebDriverException) as erro:
        logger.error("Erro no portal: %s", type(erro).__name__)
    finally:
        if driver is not None:
            driver.quit()

    with pendencias.open("w", encoding="utf-8", newline="") as fh:
        escritor = csv.DictWriter(
            fh,
            fieldnames=["numero", "fornecedor", "cnpj", "categoria", "valor", "vencimento"],
            lineterminator="\n",
        )
        escritor.writeheader()
        escritor.writerows(pendentes)
    with aprovacoes.open("w", encoding="utf-8", newline="") as fh:
        escritor = csv.DictWriter(
            fh,
            fieldnames=["numero", "centro_custo", "status", "protocolo"],
            lineterminator="\n",
        )
        escritor.writeheader()
        escritor.writerows(resultados)
    return pendencias, aprovacoes
