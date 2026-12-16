from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modules.lote import (
    decidir_status,
    mascarar_cnpj,
    normalizar_data,
    normalizar_valor,
    validar_cnpj,
)


def test_cnpj_valido_e_invalido():
    assert validar_cnpj("11.222.333/0001-81")
    assert not validar_cnpj("11.222.333/0001-00")
    assert not validar_cnpj("12.345.678/0001")
    assert not validar_cnpj("00.000.000/0000-00")


def test_normalizar_valor():
    assert normalizar_valor("1.250,00") == 1250.0
    assert normalizar_valor("R$ 12.500,00") == 12500.0
    assert normalizar_valor("830.40") == 830.4
    assert normalizar_valor("450,9") == 450.9
    assert normalizar_valor("") is None
    assert normalizar_valor("abc") is None


def test_normalizar_data():
    assert normalizar_data("05/12/2026") == "05/12/2026"
    assert normalizar_data("2026-12-06") == "06/12/2026"
    assert normalizar_data("31/02/2026") == ""


def test_decisoes_e_limites():
    assert decidir_status(100, True, "Tecnologia", 10000, 5000) == "APROVADO"
    assert decidir_status(None, True, "Limpeza", 10000, 5000) == "ERRO_CRITICO"
    assert decidir_status(-1, True, "Limpeza", 10000, 5000) == "ERRO_CRITICO"
    assert decidir_status(100, False, "Limpeza", 10000, 5000) == "REJEITADO_CADASTRO"
    assert decidir_status(10001, True, "Limpeza", 10000, 5000) == "AUDITORIA"
    assert decidir_status(6000, True, "Marketing", 10000, 5000) == "AUDITORIA"
    assert decidir_status(4000, True, "Marketing", 10000, 5000) == "APROVADO"


def test_mascara_cnpj():
    assert mascarar_cnpj("11222333000181") == "11.222.333/0001-81"
