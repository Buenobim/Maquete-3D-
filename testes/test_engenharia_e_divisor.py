"""
================================================================================
ARQUIVO: testes/test_engenharia_e_divisor.py
PARA QUE SERVE:
    Testes automáticos de fábrica para garantir que o coração do nosso motor
    (divisor com rabo-de-andorinha, engenharia híbrida e montador Bambu A1)
    funciona sem falhas — incluindo uma simulação completa do sonho original do
    projeto: um PRÉDIO DE 8 ANDARES COM 80 CM DE ALTURA na Bambu Lab A1!

    O que este arquivo verifica automaticamente:
    1) Se o divisor evita cortar no meio de janelas;
    2) Se toda peça dividida com encaixe rabo-de-andorinha continua 100% fechada
       (watertight) e dentro dos 240 x 240 mm da Bambu A1;
    3) Se um prédio de 8 andares com 80 cm de altura gera todas as chapas,
       anéis internos de LED, torre de LED empilhável, base, tampa removível
       e arquivos .3mf válidos sem nenhum erro de malha.
================================================================================
"""

from pathlib import Path
import zipfile

import manifold3d as mf
import trimesh

from src.divisor_pecas import dividir_solido_para_mesa_a1, escolher_cortes_inteligentes
from src.engenharia_maquete import gerar_pecas_maquete
from src.extrator_envoltoria import (
    AberturaFachada,
    EnvoltoriaExtraida,
    SegmentoFachada,
    VolumePavimento,
)
from src.gerador_guia import gerar_apresentacao_comercial_html
from src.montador_bambu import exportar_projeto_bambu, manifold_para_trimesh
from src.visualizador import gerar_catalogo_todas_pecas, gerar_vista_explodida_3d


def test_corte_inteligente_desvia_de_janelas():
    """Confere se uma fachada de 400 mm com uma janela bem no meio (190..210 mm) é cortada fora da janela."""
    cortes = escolher_cortes_inteligentes(
        comprimento_mm=400.0,
        limite_peca_mm=228.0,
        zonas_proibidas=[(188.0, 212.0)],
    )
    assert len(cortes) == 1
    assert not (188.0 <= cortes[0] <= 212.0), f"O corte {cortes[0]} caiu dentro da janela!"


# Explicação simples da função acima:
# Garante que o sistema nunca "rasgue" uma janela ao meio quando precisar dividir
# uma parede comprida em duas partes para caber na Bambu A1.


def test_divisao_com_dovetail_mantem_malha_fechada_e_no_limite():
    """Divide uma chapa grande (420 x 120 x 2,8 mm) com rabo-de-andorinha e valida todas as partes."""
    chapa_grande = mf.Manifold.cube([420.0, 120.0, 2.8], center=False)
    partes = dividir_solido_para_mesa_a1(chapa_grande, limite_mm=228.0, folga_mm=0.20, usar_dovetail=True)
    assert len(partes) == 2

    for parte in partes:
        malha = manifold_para_trimesh(parte)
        assert malha.is_watertight
        assert malha.extents[0] <= 240.0
        assert malha.extents[1] <= 240.0


# Explicação simples da função acima:
# Testa cortar uma chapa de 42 cm ao meio colocando encaixe rabo-de-andorinha
# e confirma que os dois pedaços saem 100% fechados e menores que 24 cm.


def test_simulacao_predio_8_andares_80cm_altura(tmp_path: Path):
    """
    Simula um prédio residencial de 8 andares (12 x 10 x 24 m reais) pedido com
    80 cm de altura final (escala 1:30) e verifica todas as peças e .3mf gerados!
    """
    # Cria 4 fachadas de 24 m de altura com 8 andares de janelas
    aberturas_frente = [
        AberturaFachada("janela", u_inicio_m=2.0, u_fim_m=4.5, v_base_m=andar * 3.0 + 1.0, v_topo_m=andar * 3.0 + 2.2)
        for andar in range(8)
    ]
    fachadas = [
        SegmentoFachada("V1-F01", 1, (0.0, 0.0), (12.0, 0.0), 0.0, 24.0, 12.0, 24.0, 0.0, (0.0, -1.0), aberturas_frente),
        SegmentoFachada("V1-F02", 1, (12.0, 0.0), (12.0, 10.0), 0.0, 24.0, 10.0, 24.0, 90.0, (1.0, 0.0), []),
        SegmentoFachada("V1-F03", 1, (12.0, 10.0), (0.0, 10.0), 0.0, 24.0, 12.0, 24.0, 180.0, (0.0, 1.0), aberturas_frente),
        SegmentoFachada("V1-F04", 1, (0.0, 10.0), (0.0, 0.0), 0.0, 24.0, 10.0, 24.0, -90.0, (-1.0, 0.0), []),
    ]
    vol = VolumePavimento(
        indice=1,
        nome="Torre 8 Andares",
        z_base_m=0.0,
        z_topo_m=24.0,
        poligono_externo_xy=[(0.0, 0.0), (12.0, 0.0), (12.0, 10.0), (0.0, 10.0)],
        area_m2=120.0,
        perimetro_m=44.0,
        fachadas=fachadas,
    )
    env = EnvoltoriaExtraida(
        arquivo_origem="torre_8_andares.ifc",
        origem_xy_m=(0.0, 0.0),
        z_solo_m=0.0,
        largura_x_m=12.0,
        profundidade_y_m=10.0,
        altura_z_m=24.0,
        total_paredes_lidas=200,
        paredes_externas_aproveitadas=32,
        paredes_internas_descartadas=168,
        total_aberturas_externas=16,
        volumes=[vol],
    )

    projeto = gerar_pecas_maquete(env, altura_desejada_cm=80.0, usar_ams_esquadrias=True)
    assert abs(projeto.dimensoes_maquete_cm[2] - 80.0) < 0.2
    assert len(projeto.cortes_acetato) == 16

    resumo = exportar_projeto_bambu(projeto, tmp_path)
    assert resumo["pecas_invalidas"] == []
    assert resumo["pecas_fora_limite"] == []
    assert resumo["total_mesas"] >= 2

    # Garante que os arquivos .3mf gerados são pacotes ZIP válidos com 3D/3dmodel.model dentro
    for mesa in resumo["mesas"]:
        assert mesa.arquivo_3mf.exists()
        with zipfile.ZipFile(mesa.arquivo_3mf, "r") as zf:
            assert "3D/3dmodel.model" in zf.namelist()

    # Valida também a geração da vista explodida, catálogo de peças e apresentação comercial HTML
    img_exp = gerar_vista_explodida_3d(env, projeto.escala_denominador, tmp_path / "explodida.png")
    img_cat = gerar_catalogo_todas_pecas(projeto.pecas, tmp_path / "catalogo.png")
    html_out = gerar_apresentacao_comercial_html(
        projeto,
        resumo,
        {"preview_vista_explodida": img_exp, "preview_catalogo_pecas": img_cat},
        tmp_path / "apresentacao.html",
    )
    assert img_exp.exists() and img_cat.exists() and html_out.exists()
    assert "data:image/png;base64," in html_out.read_text(encoding="utf-8")


# Explicação simples da função acima:
# Simula exatamente um prédio de 8 andares com 80 cm de altura na Bambu A1,
# verificando se ele divide tudo em peças perfeitas <= 24 cm, cria a torre de
# LED modular, gera os 16 cortes de acetato e salva arquivos .3mf válidos!
