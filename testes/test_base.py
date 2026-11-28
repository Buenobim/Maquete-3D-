"""
================================================================================
ARQUIVO: testes/test_base.py
PARA QUE SERVE:
    Este arquivo faz "testes de qualidade automáticos" no nosso código, como um
    inspetor de fábrica. Toda vez que rodarmos 'pytest', ele confere sozinho:
    1) Se as medidas da Bambu Lab A1 e da maquete fazem sentido físico;
    2) Se a peça-teste de calibração gera arquivos 3D 100% fechados (sem furos
       que quebram o fatiador) e dentro da mesa da Bambu A1.
================================================================================
"""

from pathlib import Path
import trimesh

from src.config import obter_configuracao_padrao
from src.calibrador import gerar_kit_calibracao


def test_configuracao_bambu_a1_valida():
    """Confere se a área segura cabe dentro da mesa real da A1 e se as espessuras são seguras."""
    cfg_a1, cfg_maq = obter_configuracao_padrao()
    assert cfg_a1.area_segura_x_mm < cfg_a1.mesa_x_mm
    assert cfg_a1.area_segura_y_mm < cfg_a1.mesa_y_mm
    assert cfg_maq.espessura_fachada_mm >= cfg_maq.espessura_minima_parede_mm
    assert cfg_maq.profundidade_rebaixo_mm < cfg_maq.espessura_fachada_mm


# Explicação simples da função acima:
# Garante que ninguém colocou sem querer uma peça maior que a mesa da Bambu A1
# ou um rebaixo de acetato mais fundo que a própria espessura da parede.


def test_kit_calibracao_gera_malhas_fechadas(tmp_path: Path):
    """Gera a peça-teste em uma pasta temporária e valida se o STL está 100% fechado e no tamanho certo."""
    resultado = gerar_kit_calibracao(pasta_destino=tmp_path)
    assert resultado["malha_fechada"] is True

    stl_conjunto = Path(resultado["conjunto_stl"])
    assert stl_conjunto.exists()

    malha = trimesh.load_mesh(stl_conjunto)
    assert malha.is_watertight
    # Conjunto precisa caber com folga na mesa da Bambu A1 (240 x 240 mm)
    assert malha.extents[0] <= 240.0
    assert malha.extents[1] <= 240.0
    # Altura máxima inclui a parede (2,8 mm) + moldurinha da janela (0,8 mm) = 3,6 mm
    assert abs(malha.extents[2] - 3.6) < 0.05


# Explicação simples da função acima:
# Testa a criação da peça-teste real, abre o arquivo STL gerado e confirma que
# ele está 100% fechado (imprimível sem erro) e exatamente com 3,6 mm de altura.
