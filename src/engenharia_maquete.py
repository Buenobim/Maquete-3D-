"""
================================================================================
ARQUIVO: src/engenharia_maquete.py
PARA QUE SERVE:
    Este é o "engenheiro de maquete" do nosso sistema. Ele pega a casca externa
    limpa extraída do IFC (Fase 3) e a transforma em todas as peças 3D reais
    prontas para impressão na Bambu Lab A1 usando o Sistema Híbrido:

    1) CHAPAS DE FACHADA DEITADAS NA MESA:
       - Espessura padrão de 2,8 mm (bloqueia luz do LED e não empena).
       - Janelas e portas vazadas na escala exata.
       - Rebaixo traseiro de 0,8 mm ao redor de cada janela para encaixar o
         acetato fosco sem vazar luz pelas bordas.
       - Moldura/esquadria externa de +0,8 mm (pode sair na mesma cor para
         pintar OU como peça separada alinhada para o Slot 2 da AMS!).
       - Pinos de encaixe na base e no topo para travar nos anéis internos.
       - Código gravado em baixo-relevo no verso para nunca errar a montagem.
    2) ANÉIS ESTRUTURAIS INTERNOS ("COSTELAS") + SUPORTE DE LED:
       - Molduras horizontais vazadas que travam as fachadas no esquadro (90°)
         e deixam o miolo oco para economizar filamento.
    3) TORRE CENTRAL DE LED:
       - Tubo vazado que encaixa no centro dos anéis para enrolar a fita LED.
    4) BASE TÉCNICA (FUNDO):
       - Base firme com fundo oco + canal traseiro escondido para o fio do LED.
    5) COBERTURA / TOPO REMOVÍVEL:
       - Tampo que fecha a maquete por cima com batente interno (sem colar),
         permitindo abrir quando precisar dar manutenção no LED.

    Todas as peças maiores que 240 x 240 mm passam automaticamente pelo
    divisor inteligente (src/divisor_pecas.py) com encaixes rabo-de-andorinha.
================================================================================
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import manifold3d as mf
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from shapely.algorithms.polylabel import polylabel
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.ops import unary_union

from src.config import ConfigImpressoraA1, ConfigMaquete, obter_configuracao_padrao
from src.divisor_pecas import (
    dividir_solido_para_mesa_a1,
    gerar_texto_baixo_relevo,
)
from src.extrator_envoltoria import (
    ElementoMalha3D,
    EnvoltoriaExtraida,
    ModeloRealExtraido,
    SegmentoFachada,
    VolumePavimento,
)
import trimesh


@dataclass
class CorteAcetato:
    """Representa um retângulo de acetato fosco que o usuário vai cortar para colar atrás de uma janela."""

    codigo_peca: str
    tipo_abertura: str
    largura_vao_mm: float
    altura_vao_mm: float
    largura_corte_mm: float   # Já inclui +4 mm (+2 mm de cada lado) para apoiar no rebaixo
    altura_corte_mm: float


# Explicação simples da classe acima:
# Cada janela vazada gera um item nesta lista dizendo exatamente de que tamanho
# você deve cortar o pedacinho de acetato fosco no estilete ou tesoura.


@dataclass
class PecaPronta:
    """Representa uma peça 3D final já dividida para caber na mesa da Bambu Lab A1 (<= 240 x 240 mm)."""

    codigo: str                     # Ex: 'V1-F01-A', 'ANEL-V1-A', 'BASE-A', 'COB-V2-A', 'TORRE-LED-1'
    categoria: str                  # 'fachada', 'anel', 'base', 'cobertura', 'led'
    descricao: str
    solido_base: mf.Manifold        # Peça principal (Slot 1 — cor base)
    solido_ams: mf.Manifold | None = None  # Detalhes opcionais (Slot 2 da AMS — ex: esquadrias)
    dimensoes_mm: tuple[float, float, float] = (0.0, 0.0, 0.0)
    volume_cm3: float = 0.0
    pos_montagem_info: dict = field(default_factory=dict)


# Explicação simples da classe acima:
# É a "caixinha" que guarda cada peça pronta para ir para a impressora: seu nome,
# o modelo 3D principal, os detalhes opcionais de outra cor (AMS) e o tamanho exato.


@dataclass
class ProjetoMaquetePronto:
    """Agrupa todas as peças geradas, a escala usada e a lista completa de cortes de acetato."""

    nome_projeto: str
    escala_denominador: float       # Ex: 150.0 significa escala 1:150
    usar_ams_esquadrias: bool
    dimensoes_maquete_cm: tuple[float, float, float]
    pecas: list[PecaPronta] = field(default_factory=list)
    cortes_acetato: list[CorteAcetato] = field(default_factory=list)
    montagem_3d_real: dict[str, mf.Manifold] = field(default_factory=dict)
    janelas_3d_mm: list[tuple[np.ndarray, np.ndarray]] = field(default_factory=list)
    com_interior: bool = False


# Explicação simples da classe acima:
# Reúne tudo o que compõe a maquete final (todas as peças prontas + lista de
# acetato + medidas finais em centímetros) para entregar ao montador da Bambu A1.


def poligono_shapely_para_manifold(poligono: Polygon | MultiPolygon, z_base: float, altura: float) -> mf.Manifold:
    """
    Converte qualquer polígono 2D do Shapely (inclusive com furos internos, como
    um anel vazado!) em um sólido 3D fechado (watertight) no Manifold3D.
    """
    if isinstance(poligono, MultiPolygon):
        partes = [poligono_shapely_para_manifold(p, z_base, altura) for p in poligono.geoms if p.area > 0.5]
        if not partes:
            return mf.Manifold()
        return mf.Manifold.batch_boolean(partes, mf.OpType.Add)

    if poligono.is_empty or poligono.area < 0.5:
        return mf.Manifold()

    if not poligono.is_valid:
        poligono = poligono.buffer(0)
        if isinstance(poligono, MultiPolygon):
            return poligono_shapely_para_manifold(poligono, z_base, altura)

    # Contorno externo precisa estar em sentido anti-horário (CCW)
    ext = list(poligono.exterior.coords)[:-1]
    if not poligono.exterior.is_ccw:
        ext = ext[::-1]

    contornos = [ext]
    # Furos internos (interiors) precisam estar em sentido horário (CW)
    for interior in poligono.interiors:
        buraco = list(interior.coords)[:-1]
        if interior.is_ccw:
            buraco = buraco[::-1]
        if len(buraco) >= 3:
            contornos.append(buraco)

    cs = mf.CrossSection(contornos)
    return mf.Manifold.extrude(cs, altura).translate([0.0, 0.0, z_base])


# Explicação simples da função acima:
# Pega uma forma 2D desenhada de cima (mesmo que tenha buracos no meio, como
# um anel de LED ou uma base vazada) e transforma em uma peça 3D sólida sem erros.


def normalizar_peca_na_origem(solido: mf.Manifold, solido_ams: mf.Manifold | None = None) -> tuple[mf.Manifold, mf.Manifold | None]:
    """Desloca a peça (e seu detalhe AMS junto) para começar exatamente em (0, 0, 0) na mesa."""
    bbox = solido.bounding_box()
    dx, dy, dz = -bbox[0], -bbox[1], -bbox[2]
    novo_base = solido.translate([dx, dy, dz])
    novo_ams = solido_ams.translate([dx, dy, dz]) if (solido_ams is not None and not solido_ams.is_empty()) else None
    return novo_base, novo_ams


# Explicação simples da função acima:
# Encosta a peça no chão (Z = 0) e no cantinho (X = 0, Y = 0), mantendo qualquer
# detalhe de segunda cor (AMS) grudado exatamente na mesma posição relativa.


def calcular_posicoes_pinos(comprimento_mm: float, espacamento_mm: float = 55.0) -> list[float]:
    """Calcula posições regulares ao longo de uma fachada para colocar os pinos de alinhamento."""
    if comprimento_mm < 22.0:
        return [comprimento_mm / 2.0]
    margem = min(14.0, comprimento_mm * 0.22)
    util = comprimento_mm - 2.0 * margem
    if util <= 10.0:
        return [comprimento_mm / 2.0]
    qtd = max(2, int(round(util / espacamento_mm)) + 1)
    return [round(float(x), 2) for x in np.linspace(margem, comprimento_mm - margem, qtd)]


# Explicação simples da função acima:
# Distribui os pinos de encaixe ao longo da parede (a cada ~5,5 cm) para que a
# fachada trave bem firme e reta na base e nos anéis internos.


def construir_chapas_de_fachada(
    fachada: SegmentoFachada,
    fator_mm: float,
    cfg_maq: ConfigMaquete,
    usar_ams_esquadrias: bool,
    limite_peca_mm: float,
) -> tuple[list[PecaPronta], list[CorteAcetato]]:
    """
    Constrói 1 ou mais chapas de fachada DEITADAS na mesa da Bambu A1 a partir de
    um SegmentoFachada: inclui vãos de janelas/portas, rebaixo traseiro p/ acetato,
    moldura externa (1 cor ou AMS), pinos de alinhamento, divisão inteligente com
    dovetail e código gravado em baixo-relevo no verso.
    """
    comp_mm = fachada.comprimento_m * fator_mm
    alt_mm = fachada.altura_m * fator_mm
    esp = cfg_maq.espessura_fachada_mm

    # Ignora micro-segmentos menores que 10 mm na escala (são absorvidos nas quinas)
    if comp_mm < 10.0 or alt_mm < 8.0:
        return [], []

    # 1. Placa base da chapa deitada (X = comprimento, Y = altura, Z = 0..espessura)
    chapa = mf.Manifold.cube([comp_mm, alt_mm, esp], center=False)

    # 2. Pinos-abas de encaixe na base (Y < 0) e no topo (Y > alt_mm) para travar nos anéis/base
    larg_pino = 7.0
    proj_pino = 2.6
    pos_pinos = calcular_posicoes_pinos(comp_mm)
    for px in pos_pinos:
        pino_base = mf.Manifold.cube([larg_pino, proj_pino + 0.5, esp], center=False).translate(
            [px - larg_pino / 2.0, -proj_pino, 0.0]
        )
        pino_topo = mf.Manifold.cube([larg_pino, proj_pino + 0.5, esp], center=False).translate(
            [px - larg_pino / 2.0, alt_mm - 0.5, 0.0]
        )
        chapa = chapa + pino_base + pino_topo

    # 3. Processa janelas e portas: furo passante + rebaixo traseiro p/ acetato + moldura externa
    zonas_proibidas_x: list[tuple[float, float]] = []
    zonas_proibidas_y: list[tuple[float, float]] = []
    molduras_lista: list[mf.Manifold] = []
    cortes_acetato_brutos: list[tuple[float, float, float, float, str, float, float, float, float]] = []

    margem_borda = 1.8
    borda_ac = cfg_maq.largura_borda_acetato_mm
    prof_reb = cfg_maq.profundidade_rebaixo_mm

    for ab in fachada.aberturas:
        u0 = max(margem_borda, ab.u_inicio_m * fator_mm)
        u1 = min(comp_mm - margem_borda, ab.u_fim_m * fator_mm)
        v0 = max(margem_borda, ab.v_base_m * fator_mm)
        v1 = min(alt_mm - margem_borda, ab.v_topo_m * fator_mm)

        larg_ab = u1 - u0
        alt_ab = v1 - v0

        # Só vaza aberturas imprimíveis com nitidez (>= 2,2 x 2,2 mm na escala)
        if larg_ab < 2.2 or alt_ab < 2.2:
            continue

        zonas_proibidas_x.append((max(0.0, u0 - 3.0), min(comp_mm, u1 + 3.0)))
        zonas_proibidas_y.append((max(0.0, v0 - 3.0), min(alt_mm, v1 + 3.0)))

        # Furo passante da janela/porta
        furo = mf.Manifold.cube([larg_ab, alt_ab, esp + 2.0], center=False).translate([u0, v0, -1.0])
        chapa = chapa - furo

        # Rebaixo traseiro (em Z = 0..prof_reb) para apoiar o acetato fosco sem vazar luz
        rx0 = max(0.8, u0 - borda_ac)
        rx1 = min(comp_mm - 0.8, u1 + borda_ac)
        ry0 = max(0.8, v0 - borda_ac)
        ry1 = min(alt_mm - 0.8, v1 + borda_ac)
        rebaixo = mf.Manifold.cube([rx1 - rx0, ry1 - ry0, prof_reb + 0.4], center=False).translate(
            [rx0, ry0, -0.4]
        )
        chapa = chapa - rebaixo

        # Registra medida exata de corte do acetato (folga de 0,5 mm dentro do rebaixo)
        larg_ac = round((rx1 - rx0) - 0.8, 1)
        alt_ac = round((ry1 - ry0) - 0.8, 1)
        cortes_acetato_brutos.append((u0, u1, v0, v1, ab.tipo, round(larg_ab, 1), round(alt_ab, 1), larg_ac, alt_ac))

        # Moldura externa de esquadria (+0,8 mm de relevo sobre a face externa Z = esp)
        lm = max(0.85, cfg_maq.detalhe_minimo_mm)
        am = 0.8
        mx0 = max(0.2, u0 - lm)
        mx1 = min(comp_mm - 0.2, u1 + lm)
        my0 = max(0.2, v0 - lm)
        my1 = min(alt_mm - 0.2, v1 + lm)
        mol_ext = mf.Manifold.cube([mx1 - mx0, my1 - my0, am], center=False).translate([mx0, my0, esp])
        mol_furo = mf.Manifold.cube([larg_ab, alt_ab, am + 2.0], center=False).translate([u0, v0, esp - 1.0])
        moldura = mol_ext - mol_furo
        if not moldura.is_empty():
            molduras_lista.append(moldura)

    solido_molduras = mf.Manifold.batch_boolean(molduras_lista, mf.OpType.Add) if molduras_lista else None

    # Se o usuário NÃO quiser AMS nas esquadrias, funde as molduras direto na chapa (1 cor só)
    if solido_molduras is not None and not usar_ams_esquadrias:
        chapa = chapa + solido_molduras
        solido_molduras = None

    # 4. Divide automaticamente em módulos <= limite_peca_mm desviando das janelas em X e Y (com dovetail!)
    partes_base = dividir_solido_para_mesa_a1(
        chapa,
        limite_mm=limite_peca_mm,
        folga_mm=cfg_maq.folga_encaixe_mm,
        zonas_proibidas_x=zonas_proibidas_x,
        zonas_proibidas_y=zonas_proibidas_y,
        usar_dovetail=True,
    )

    pecas_prontas: list[PecaPronta] = []
    cortes_acetato_finais: list[CorteAcetato] = []

    for idx_parte, parte_base in enumerate(partes_base):
        sufixo = f"-{chr(65 + idx_parte)}" if len(partes_base) > 1 else ""
        codigo_final = f"{fachada.codigo}{sufixo}"

        bbox_p = parte_base.bounding_box()
        px_min, py_min, _, px_max, py_max, _ = bbox_p

        # Recorta as molduras AMS exatamente na região desta sub-parte (caso tenha sido dividida)
        parte_ams = None
        if solido_molduras is not None:
            caixa_recorte = mf.Manifold.cube(
                [(px_max - px_min) + 2.0, (py_max - py_min) + 2.0, 10.0], center=False
            ).translate([px_min - 1.0, py_min - 1.0, esp - 0.5])
            cand_ams = solido_molduras ^ caixa_recorte
            if not cand_ams.is_empty():
                parte_ams = cand_ams

        # Grava o código discreto em baixo-relevo no verso (face interna Z = 0) perto do canto inferior esquerdo
        if (px_max - px_min) >= 32.0 and (py_max - py_min) >= 16.0:
            texto_mf = gerar_texto_baixo_relevo(
                codigo_final,
                pos_x=px_min + 5.0,
                pos_y=max(py_min + 4.5, 3.0),
                z_inicio=-0.1,
                profundidade=0.55,
                altura_letra=4.2,
                espessura_traco=0.8,
            )
            if texto_mf is not None:
                parte_base = parte_base - texto_mf

        # Normaliza na origem (0, 0, 0) para ir limpinha para a mesa da Bambu A1
        parte_base, parte_ams = normalizar_peca_na_origem(parte_base, parte_ams)
        b_norm = parte_base.bounding_box()
        dims = (
            round(float(b_norm[3] - b_norm[0]), 2),
            round(float(b_norm[4] - b_norm[1]), 2),
            round(float(b_norm[5] - b_norm[2]), 2),
        )
        if parte_ams is not None:
            b_ams = parte_ams.bounding_box()
            dims = (dims[0], dims[1], round(float(max(b_norm[5], b_ams[5]) - b_norm[2]), 2))

        vol_cm3 = round(float(parte_base.volume()) / 1000.0, 2)

        pecas_prontas.append(
            PecaPronta(
                codigo=codigo_final,
                categoria="fachada",
                descricao=f"Chapa de fachada {codigo_final} (Vol {fachada.indice_volume}, deitada na mesa)",
                solido_base=parte_base,
                solido_ams=parte_ams,
                dimensoes_mm=dims,
                volume_cm3=vol_cm3,
                pos_montagem_info={
                    "volume": fachada.indice_volume,
                    "inicio_xy_mm": [round(fachada.ponto_inicio_xy[0] * fator_mm, 1), round(fachada.ponto_inicio_xy[1] * fator_mm, 1)],
                    "fim_xy_mm": [round(fachada.ponto_fim_xy[0] * fator_mm, 1), round(fachada.ponto_fim_xy[1] * fator_mm, 1)],
                    "z_base_mm": round(fachada.z_base_m * fator_mm, 1),
                    "z_topo_mm": round(fachada.z_topo_m * fator_mm, 1),
                },
            )
        )

        # Associa cada corte de acetato ao código exato da sub-peça onde aquela janela caiu (em X e em Y!)
        for (u0, u1, v0, v1, tipo_ab, lv, av, lac, aac) in cortes_acetato_brutos:
            centro_u = (u0 + u1) / 2.0
            centro_v = (v0 + v1) / 2.0
            if (px_min - 0.5 <= centro_u <= px_max + 0.5) and (py_min - 0.5 <= centro_v <= py_max + 0.5):
                cortes_acetato_finais.append(
                    CorteAcetato(
                        codigo_peca=codigo_final,
                        tipo_abertura=tipo_ab,
                        largura_vao_mm=lv,
                        altura_vao_mm=av,
                        largura_corte_mm=lac,
                        altura_corte_mm=aac,
                    )
                )

    return pecas_prontas, cortes_acetato_finais


# Explicação simples da função acima:
# Transforma cada parede externa do prédio em chapas prontas para imprimir
# deitadas: já fura as janelas, cava o espaço do acetato, faz as esquadrias
# (prontas para a AMS se quiser), coloca os pinos de encaixe, divide com
# rabo-de-andorinha se passar de 24 cm e carimba o código no verso!


def construir_anel_estrutural_led(
    volume: VolumePavimento,
    fator_mm: float,
    cfg_maq: ConfigMaquete,
    limite_peca_mm: float,
    sufixo_nivel: str = "",
) -> tuple[list[PecaPronta], tuple[float, float]]:
    """
    Cria o anel estrutural interno ("costela") vazado de um pavimento com suporte
    central (polylabel) para encaixar a torre da fita LED e economizar filamento.
    """
    pts_mm = [(x * fator_mm, y * fator_mm) for x, y in volume.poligono_externo_xy]
    poly_ext = Polygon(pts_mm)
    if not poly_ext.is_valid:
        poly_ext = poly_ext.buffer(0)

    # Anel recuado exatamente pela espessura da fachada para encaixar por dentro
    poly_borda = poly_ext.buffer(-cfg_maq.espessura_fachada_mm * 0.5, join_style=2)
    poly_miolo = poly_borda.buffer(-cfg_maq.largura_anel_estrutural_mm, join_style=2)
    if isinstance(poly_borda, MultiPolygon):
        poly_borda = max(poly_borda.geoms, key=lambda g: g.area)

    anel_2d = poly_borda.difference(poly_miolo) if not poly_miolo.is_empty else poly_borda

    # Encontra o melhor ponto interno (polylabel) para o suporte central da torre de LED
    centro_led = polylabel(poly_borda, tolerance=1.0)
    cx, cy = float(centro_led.x), float(centro_led.y)
    raio_furo_led = (cfg_maq.diametro_torre_led_mm / 2.0) + cfg_maq.folga_encaixe_mm
    raio_ext_suporte = raio_furo_led + 5.0

    suporte_led = centro_led.buffer(raio_ext_suporte).difference(centro_led.buffer(raio_furo_led))

    # Cria travessas em cruz (X e Y) ligando o suporte da torre de LED às paredes do anel
    minx, miny, maxx, maxy = poly_borda.bounds
    trav_h = box(minx, cy - 3.0, maxx, cy + 3.0).intersection(poly_borda)
    trav_v = box(cx - 3.0, miny, cx + 3.0, maxy).intersection(poly_borda)
    travessas = unary_union([trav_h, trav_v]).difference(centro_led.buffer(raio_furo_led))

    geometria_anel_2d = unary_union([anel_2d, suporte_led, travessas])
    solido_anel = poligono_shapely_para_manifold(geometria_anel_2d, 0.0, cfg_maq.espessura_anel_estrutural_mm)

    partes = dividir_solido_para_mesa_a1(
        solido_anel, limite_mm=limite_peca_mm, folga_mm=cfg_maq.folga_encaixe_mm, usar_dovetail=True
    )

    pecas: list[PecaPronta] = []
    for idx, parte in enumerate(partes):
        letra = f"-{chr(65 + idx)}" if len(partes) > 1 else ""
        cod = f"ANEL-V{volume.indice}{sufixo_nivel}{letra}"
        parte, _ = normalizar_peca_na_origem(parte)
        b = parte.bounding_box()
        dims = (round(float(b[3] - b[0]), 2), round(float(b[4] - b[1]), 2), round(float(b[5] - b[2]), 2))
        pecas.append(
            PecaPronta(
                codigo=cod,
                categoria="anel",
                descricao=f"Anel estrutural interno vazado c/ suporte de LED (Vol {volume.indice})",
                solido_base=parte,
                dimensoes_mm=dims,
                volume_cm3=round(float(parte.volume()) / 1000.0, 2),
            )
        )

    return pecas, (cx, cy)


# Explicação simples da função acima:
# Em vez de gastar quilos de PLA imprimindo uma laje maciça, cria uma "costela"
# vazada que trava as paredes no esquadro e já traz o aro no meio para encaixar a torre de LED.


def construir_base_tecnica(
    volume_terreo: VolumePavimento,
    fator_mm: float,
    cfg_maq: ConfigMaquete,
    limite_peca_mm: float,
) -> list[PecaPronta]:
    """
    Constrói a base de apoio da maquete (contorno do térreo + borda de 8 mm),
    oca por baixo para economizar PLA e com canal traseiro escondido para o fio do LED.
    """
    pts_mm = [(x * fator_mm, y * fator_mm) for x, y in volume_terreo.poligono_externo_xy]
    poly_terreo = Polygon(pts_mm)
    if not poly_terreo.is_valid:
        poly_terreo = poly_terreo.buffer(0)

    poly_base = poly_terreo.buffer(8.0, join_style=2)
    if isinstance(poly_base, MultiPolygon):
        poly_base = max(poly_base.geoms, key=lambda g: g.area)

    alt_base = cfg_maq.altura_base_tecnica_mm  # 12 mm padrão
    esp_tampo = 3.2
    solido_base = poligono_shapely_para_manifold(poly_base, 0.0, alt_base)

    # Cava a parte de baixo (Z = 0 até alt_base - esp_tampo) deixando paredes perimetrais de 6 mm
    cavidade_2d = poly_base.buffer(-6.0, join_style=2)
    if not cavidade_2d.is_empty:
        cavidade_3d = poligono_shapely_para_manifold(cavidade_2d, -0.5, (alt_base - esp_tampo) + 0.5)
        solido_base = solido_base - cavidade_3d

    # Canal central no fundo (eixo Y até a borda traseira) para passar o fio da fonte do LED
    minx, miny, maxx, maxy = poly_base.bounds
    cx = (minx + maxx) / 2.0
    canal = mf.Manifold.cube(
        [cfg_maq.canal_fio_led_largura_mm, (maxy - miny) * 0.6, cfg_maq.canal_fio_led_altura_mm + 0.5],
        center=False,
    ).translate([cx - cfg_maq.canal_fio_led_largura_mm / 2.0, (miny + maxy) / 2.0, -0.5])
    solido_base = solido_base - canal

    # Furo central de passagem do fio subindo do fundo da base até a torre do LED
    centro_led = polylabel(poly_terreo, tolerance=1.0)
    furo_fio = mf.Manifold.cylinder(
        height=alt_base + 2.0, radius_low=6.0, circular_segments=24, center=False
    ).translate([float(centro_led.x), float(centro_led.y), -1.0])
    solido_base = solido_base - furo_fio

    # Canaleta de encaixe no topo da base (rasgo contínuo de 2,0 mm de profundidade acompanhando a linha das fachadas)
    borda_ext = poly_terreo.buffer(cfg_maq.folga_encaixe_mm, join_style=2)
    borda_int = poly_terreo.buffer(-(cfg_maq.espessura_fachada_mm + cfg_maq.folga_encaixe_mm), join_style=2)
    if not borda_int.is_empty:
        rasgo_2d = borda_ext.difference(borda_int)
        rasgo_3d = poligono_shapely_para_manifold(rasgo_2d, alt_base - 2.0, 3.0)
        solido_base = solido_base - rasgo_3d

    partes = dividir_solido_para_mesa_a1(
        solido_base, limite_mm=limite_peca_mm, folga_mm=cfg_maq.folga_encaixe_mm, usar_dovetail=True
    )

    pecas: list[PecaPronta] = []
    for idx, parte in enumerate(partes):
        letra = f"-{chr(65 + idx)}" if len(partes) > 1 else ""
        cod = f"BASE{letra}"
        parte, _ = normalizar_peca_na_origem(parte)
        b = parte.bounding_box()
        dims = (round(float(b[3] - b[0]), 2), round(float(b[4] - b[1]), 2), round(float(b[5] - b[2]), 2))
        pecas.append(
            PecaPronta(
                codigo=cod,
                categoria="base",
                descricao="Base técnica oca c/ canaleta p/ fachadas e passagem oculta de fio do LED",
                solido_base=parte,
                dimensoes_mm=dims,
                volume_cm3=round(float(parte.volume()) / 1000.0, 2),
            )
        )
    return pecas


# Explicação simples da função acima:
# Cria o "chão" da maquete: firme, com borda bonita, oco por baixo para gastar
# menos plástico, com o túnel escondido para o cabo do LED e uma canaleta onde
# todas as fachadas do térreo se encaixam retas sem erro!


def construir_coberturas(
    volumes: list[VolumePavimento],
    fator_mm: float,
    cfg_maq: ConfigMaquete,
    limite_peca_mm: float,
) -> list[PecaPronta]:
    """
    Gera a cobertura de cada volume:
    - Se há um volume acima, recorta automaticamente o miolo onde o andar de cima
      se apoia (deixando a luz do LED subir livremente).
    - No último volume (topo do prédio), cria uma TAMPA REMOVÍVEL com batente
      interno de 3 mm para abrir por cima quando precisar dar manutenção no LED.
    """
    pecas: list[PecaPronta] = []

    for i, vol in enumerate(volumes):
        pts_mm = [(x * fator_mm, y * fator_mm) for x, y in vol.poligono_externo_xy]
        poly_atual = Polygon(pts_mm)
        if not poly_atual.is_valid:
            poly_atual = poly_atual.buffer(0)

        eh_topo_final = (i == len(volumes) - 1)
        esp_tampa = 2.6

        if not eh_topo_final:
            # Recorta o contorno do volume superior para formar a laje-terraço vazada no meio
            pts_sup = [(x * fator_mm, y * fator_mm) for x, y in volumes[i + 1].poligono_externo_xy]
            poly_sup = Polygon(pts_sup)
            if not poly_sup.is_valid:
                poly_sup = poly_sup.buffer(0)
            miolo_aberto = poly_sup.buffer(-cfg_maq.espessura_fachada_mm, join_style=2)
            cobertura_2d = poly_atual.difference(miolo_aberto) if not miolo_aberto.is_empty else poly_atual
            solido = poligono_shapely_para_manifold(cobertura_2d, 0.0, esp_tampa)
            desc = f"Cobertura intermediária Vol {vol.indice} (vazada p/ encaixe do Vol {vol.indice + 1} e LED)"
        else:
            # Tampa removível do topo: placa externa + batente interno (3 mm) que encaixa sem colar
            solido = poligono_shapely_para_manifold(poly_atual, 0.0, esp_tampa)
            batente_ext = poly_atual.buffer(-(cfg_maq.espessura_fachada_mm + cfg_maq.folga_encaixe_mm), join_style=2)
            batente_int = batente_ext.buffer(-4.0, join_style=2)
            if not batente_ext.is_empty:
                batente_2d = batente_ext.difference(batente_int) if not batente_int.is_empty else batente_ext
                solido = solido + poligono_shapely_para_manifold(batente_2d, esp_tampa, 3.0)
            desc = f"Tampa de cobertura REMOVÍVEL (Vol {vol.indice}) c/ batente interno p/ manutenção do LED"

        if solido.is_empty():
            continue

        partes = dividir_solido_para_mesa_a1(
            solido, limite_mm=limite_peca_mm, folga_mm=cfg_maq.folga_encaixe_mm, usar_dovetail=True
        )
        for idx, parte in enumerate(partes):
            letra = f"-{chr(65 + idx)}" if len(partes) > 1 else ""
            cod = f"COB-V{vol.indice}{letra}"
            parte, _ = normalizar_peca_na_origem(parte)
            b = parte.bounding_box()
            dims = (round(float(b[3] - b[0]), 2), round(float(b[4] - b[1]), 2), round(float(b[5] - b[2]), 2))
            pecas.append(
                PecaPronta(
                    codigo=cod,
                    categoria="cobertura",
                    descricao=desc,
                    solido_base=parte,
                    dimensoes_mm=dims,
                    volume_cm3=round(float(parte.volume()) / 1000.0, 2),
                )
            )

    return pecas


# Explicação simples da função acima:
# Fecha os telhados de cada bloco do prédio. No último andar, a tampa ganha um
# "degrau" por baixo que encaixa por dentro das paredes sem precisar colar —
# assim você levanta o telhado com a mão sempre que quiser mexer no LED!


def construir_torre_led(altura_interna_mm: float, cfg_maq: ConfigMaquete) -> list[PecaPronta]:
    """
    Cria o tubo central perfurado onde você enrola a fita LED em espiral para
    iluminar todas as fachadas de forma uniforme. Se o prédio for muito alto
    (ex: 80 cm), divide automaticamente em módulos empilháveis de até 210 mm.
    """
    altura_util = max(25.0, altura_interna_mm - 8.0)
    raio_ext = cfg_maq.diametro_torre_led_mm / 2.0
    raio_int = max(4.0, raio_ext - 2.2)

    max_modulo = 210.0
    num_modulos = max(1, int(math.ceil(altura_util / max_modulo)))
    alt_modulo = altura_util / num_modulos

    pecas: list[PecaPronta] = []
    for i in range(num_modulos):
        ext = mf.Manifold.cylinder(height=alt_modulo, radius_low=raio_ext, circular_segments=32, center=False)
        furo = mf.Manifold.cylinder(height=alt_modulo + 2.0, radius_low=raio_int, circular_segments=32, center=False).translate([0.0, 0.0, -1.0])
        tubo = ext - furo

        # Se houver módulo acima, adiciona colar de encaixe no topo para empilhar retinho
        if i < num_modulos - 1:
            colar_ext = mf.Manifold.cylinder(height=8.0, radius_low=raio_int - cfg_maq.folga_encaixe_mm, circular_segments=32, center=False).translate([0.0, 0.0, alt_modulo])
            colar_furo = mf.Manifold.cylinder(height=10.0, radius_low=max(3.0, raio_int - 2.2), circular_segments=32, center=False).translate([0.0, 0.0, alt_modulo - 1.0])
            tubo = tubo + (colar_ext - colar_furo)

        tubo, _ = normalizar_peca_na_origem(tubo)
        b = tubo.bounding_box()
        dims = (round(float(b[3] - b[0]), 2), round(float(b[4] - b[1]), 2), round(float(b[5] - b[2]), 2))
        pecas.append(
            PecaPronta(
                codigo=f"TORRE-LED-{i + 1}",
                categoria="led",
                descricao=f"Módulo {i + 1}/{num_modulos} da torre central p/ enrolar fita LED em espiral",
                solido_base=tubo,
                dimensoes_mm=dims,
                volume_cm3=round(float(tubo.volume()) / 1000.0, 2),
            )
        )

    return pecas


# Explicação simples da função acima:
# Cria o tubinho central que fica em pé no meio da maquete oca. Você só enrola
# a fita LED ao redor dele — assim a luz bate igual em todas as janelas!


def gerar_pecas_maquete(
    envoltoria: EnvoltoriaExtraida,
    escala_denominador: float | None = None,
    altura_desejada_cm: float | None = None,
    usar_ams_esquadrias: bool = True,
    cfg_a1: ConfigImpressoraA1 | None = None,
    cfg_maq: ConfigMaquete | None = None,
) -> ProjetoMaquetePronto:
    """
    Orquestrador completo da Fase 4: calcula a escala exata (seja por escala 1:N
    ou por altura final em cm) e gera todas as chapas de fachada, anéis de LED,
    torre de LED, base técnica e coberturas — tudo <= 240 x 240 mm.
    """
    if cfg_a1 is None or cfg_maq is None:
        cfg_a1, cfg_maq = obter_configuracao_padrao()

    # Calcula o fator de escala (quantos milímetros na maquete equivalem a 1 metro real)
    if altura_desejada_cm is not None and altura_desejada_cm > 0:
        escala_denominador = (envoltoria.altura_z_m * 100.0) / altura_desejada_cm
    elif escala_denominador is None:
        escala_denominador = 150.0

    fator_mm = 1000.0 / escala_denominador
    # Limite seguro por peça deixando 12 mm de margem para dentes dovetail + brim dentro dos 240 mm
    limite_peca_mm = min(cfg_a1.area_segura_x_mm, cfg_a1.area_segura_y_mm) - 12.0

    todas_pecas: list[PecaPronta] = []
    todos_acetatos: list[CorteAcetato] = []

    # 1. Chapas de fachada deitadas (para todos os volumes)
    for vol in envoltoria.volumes:
        for fachada in vol.fachadas:
            pecas_f, acetatos_f = construir_chapas_de_fachada(
                fachada, fator_mm, cfg_maq, usar_ams_esquadrias, limite_peca_mm
            )
            todas_pecas.extend(pecas_f)
            todos_acetatos.extend(acetatos_f)

    # 2. Anéis estruturais internos + suporte de LED (1 por volume + anéis extras se volume > 120 mm de altura)
    for vol in envoltoria.volumes:
        alt_vol_mm = (vol.z_topo_m - vol.z_base_m) * fator_mm
        qtd_aneis = max(1, int(math.ceil(alt_vol_mm / 120.0)))
        for idx_anel in range(qtd_aneis):
            suf = f"-N{idx_anel + 1}" if qtd_aneis > 1 else ""
            pecas_anel, _ = construir_anel_estrutural_led(vol, fator_mm, cfg_maq, limite_peca_mm, sufixo_nivel=suf)
            todas_pecas.extend(pecas_anel)

    # 3. Base técnica (acompanha o Volume 1 / Térreo)
    if envoltoria.volumes:
        todas_pecas.extend(construir_base_tecnica(envoltoria.volumes[0], fator_mm, cfg_maq, limite_peca_mm))

    # 4. Coberturas (lajes intermediárias vazadas + tampa superior removível)
    todas_pecas.extend(construir_coberturas(envoltoria.volumes, fator_mm, cfg_maq, limite_peca_mm))

    # 5. Torre central de LED
    altura_total_mm = envoltoria.altura_z_m * fator_mm
    todas_pecas.extend(construir_torre_led(altura_total_mm, cfg_maq))

    dim_cm = (
        round((envoltoria.largura_x_m * fator_mm) / 10.0, 1),
        round((envoltoria.profundidade_y_m * fator_mm) / 10.0, 1),
        round((envoltoria.altura_z_m * fator_mm) / 10.0, 1),
    )

    return ProjetoMaquetePronto(
        nome_projeto=Path(envoltoria.arquivo_origem).stem,
        escala_denominador=round(escala_denominador, 2),
        usar_ams_esquadrias=usar_ams_esquadrias,
        dimensoes_maquete_cm=dim_cm,
        pecas=todas_pecas,
        cortes_acetato=todos_acetatos,
    )


# Explicação simples da função acima:
# É a linha de montagem completa da engenharia: você informa o prédio limpo e a
# escala (ou a altura em cm, tipo "80 cm") e ela devolve todas as peças 3D
# prontas para fatiar + a lista completa de cortes do acetato fosco!


# ==============================================================================
# EVOLUÇÃO v2.0 — ENGENHARIA HÍBRIDA A PARTIR DA GEOMETRIA 3D REAL DO IFC
# (Preserva 100% de fidelidade a marquises, degraus de platibanda, ACM,
#  barrilete/caixa d'água, claraboias e todas as janelas reais dos 2 andares!)
# ==============================================================================


def _garantir_espessura_minima_verts(verts_mm: np.ndarray, espessura_min_mm: float) -> np.ndarray:
    """
    Se uma peça real do IFC ficou fina demais na escala (ex: telhado de 1 cm ou
    placa ACM de 5 cm virando < 1 mm em 1:150), engrossa suavemente apenas o eixo
    mais fino ao redor do centro da peça para o bico de 0,4 mm imprimir firme!
    """
    v = verts_mm.copy()
    vmin = v.min(axis=0)
    vmax = v.max(axis=0)
    ext = vmax - vmin

    for eixo in range(3):
        if ext[eixo] < espessura_min_mm:
            centro = (vmin[eixo] + vmax[eixo]) / 2.0
            if ext[eixo] > 1e-4:
                fator = espessura_min_mm / ext[eixo]
                v[:, eixo] = centro + (v[:, eixo] - centro) * fator
            else:
                # Geometria plana (espessura zero) -> será tratada no fallback de caixa
                pass
    return v


# Explicação simples da função acima:
# Impede que paredes finas ou chapas de ACM sumam no fatiador: se alguma dimensão
# ficou menor que 2 mm depois de reduzir para a escala, ela é reforçada para 2 mm
# sem mover o centro da peça nem apagar os furos das janelas!


def _extrair_poligono_topo_2d(malha: trimesh.Trimesh):
    """
    Lê os triângulos horizontais voltados para cima de uma laje ou telhado e
    devolve o contorno 2D exato (Shapely Polygon/MultiPolygon), preservando
    formatos em L, U, chanfros e ângulos rotacionados sem nunca usar caixa reta!
    """
    try:
        verts = np.asarray(malha.vertices, dtype=np.float64)
        faces = np.asarray(malha.faces, dtype=np.int32)
        normais = np.asarray(malha.face_normals, dtype=np.float64)
        mask_topo = np.abs(normais[:, 2]) > 0.65
        if not np.any(mask_topo):
            return None

        polys = []
        for f in faces[mask_topo]:
            pts = verts[f, :2]
            p = Polygon(pts)
            if p.is_valid and p.area > 0.25:
                polys.append(p)
        if not polys:
            return None

        uniao = unary_union(polys).buffer(0.05, join_style=2).buffer(-0.05, join_style=2)
        return None if uniao.is_empty else uniao
    except Exception:
        return None


# Explicação simples da função acima:
# Olha uma laje de cima e tira o "molde" exato dela em 2D (mesmo quando o prédio
# é torto/inclinado ou em formato de L), para podermos vazar só o miolo sem nunca
# cortar a borda visível da fachada!


def _extrudar_laje_por_topo_2d(malha: trimesh.Trimesh, espessura_min_mm: float = 2.0) -> mf.Manifold | None:
    """
    Fallback exato (sem convex_hull!) para lajes e telhados em formato de L, U ou
    com buracos de claraboia: projeta os triângulos voltados para cima em 2D,
    preserva o recorte exato e extruda de z_min até z_max!
    """
    try:
        verts = np.asarray(malha.vertices, dtype=np.float64)
        z_min = float(verts[:, 2].min())
        z_max = float(verts[:, 2].max())
        altura = max(z_max - z_min, espessura_min_mm)
        uniao = _extrair_poligono_topo_2d(malha)
        if uniao is None:
            return None
        return poligono_shapely_para_manifold(uniao, z_min, altura)
    except Exception:
        return None


# Explicação simples da função acima:
# Quando um telhado ou laje em formato de "L" vem com defeitinho do Revit, esta
# função lê o contorno verdadeiro de cima dele e reconstrói uma laje 100% fiel
# sem nunca deformar o formato em L!


def _separar_componentes_malha(verts: np.ndarray, faces: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
    """
    Separa uma malha 3D composta (como uma grade com 30 barras ou uma porta dupla
    com batente, folhas e quadradinhos) em suas pecinhas individuais conectadas
    usando SciPy (super rápido e sem depender do pacote networkx!).
    """
    if len(faces) == 0 or len(verts) < 3:
        return []
    n_v = len(verts)
    e0 = np.concatenate([faces[:, 0], faces[:, 1], faces[:, 2]])
    e1 = np.concatenate([faces[:, 1], faces[:, 2], faces[:, 0]])
    adj = csr_matrix((np.ones(len(e0), dtype=np.int8), (e0, e1)), shape=(n_v, n_v))
    n_comp, labels = connected_components(adj, directed=False)
    face_labels = labels[faces[:, 0]]
    componentes: list[tuple[np.ndarray, np.ndarray]] = []
    for cid in range(n_comp):
        f_sub = faces[face_labels == cid]
        if len(f_sub) < 4:
            continue
        uniq, inv = np.unique(f_sub, return_inverse=True)
        componentes.append((verts[uniq].copy(), inv.reshape(-1, 3).astype(np.int32)))
    return componentes


# Explicação simples da função acima:
# Desmonta uma grade, janela ou porta em cada barrinha/moldura solta que a compõe,
# para engrossarmos cada barrinha individualmente até ficar imprimível sem tampar os vãos!


def _converter_grade_para_manifold(
    verts_mm: np.ndarray,
    faces: np.ndarray,
    espessura_barra_mm: float = 1.15,
) -> mf.Manifold | None:
    """
    Converte um guarda-corpo (IfcRailing) em um sólido 100% imprimível na Bambu A1:
    separa cada tubo/montante individual da grade e engrossa cada barrinha fina para
    no mínimo 1,15 mm (cerca de 3 linhas do bico de 0,4 mm) sem fundir os vãos!
    """
    try:
        componentes = _separar_componentes_malha(verts_mm, faces)
        barras_mf: list[mf.Manifold] = []

        for v, f in componentes:
            if len(v) < 4 or len(f) < 4:
                continue
            v_eng = _garantir_espessura_minima_verts(v, espessura_barra_mm)
            sol = _malha_para_manifold_seguro(v_eng, f, espessura_min_mm=espessura_barra_mm, eh_laje_horizontal=False)
            if sol is not None and not sol.is_empty():
                barras_mf.append(sol)

        if not barras_mf:
            return None
        return mf.Manifold.batch_boolean(barras_mf, mf.OpType.Add) if len(barras_mf) > 1 else barras_mf[0]
    except Exception:
        return None


# Explicação simples da função acima:
# Pega cada barrinha e poste do guarda-corpo do terraço, dá uma grossura mínima
# de 1,15 mm para não quebrar na hora de tirar da mesa da Bambu A1 e une tudo em
# uma grade fiel e 100% fechada!


def _converter_esquadria_para_manifold(
    verts_mm: np.ndarray,
    faces: np.ndarray,
    espessura_min_mm: float = 0.90,
) -> mf.Manifold | None:
    """
    Converte a parte opaca real de uma janela (IfcWindow) ou porta (IfcDoor) do
    IFC — batentes, molduras, quadradinhos/pinázios e folhas de porta — em um
    sólido 3D 100% fechado e imprimível na Bambu A1 (descartando micro-parafusos
    menores que 1,2 mm e engrossando perfis finos para >= 0,90 mm!).
    """
    try:
        componentes = _separar_componentes_malha(verts_mm, faces)
        pecas_mf: list[mf.Manifold] = []

        for v, f in componentes:
            if len(v) < 4 or len(f) < 4:
                continue
            ext = v.max(axis=0) - v.min(axis=0)
            # Descarta micro-ferragens/parafusos invisíveis (< 1,2 mm na maior dimensão)
            if float(ext.max()) < 1.2:
                continue
            v_eng = _garantir_espessura_minima_verts(v, espessura_min_mm)
            sol = _malha_para_manifold_seguro(v_eng, f, espessura_min_mm=espessura_min_mm, eh_laje_horizontal=False)
            if sol is not None and not sol.is_empty():
                pecas_mf.append(sol)

        if not pecas_mf:
            return None
        return mf.Manifold.batch_boolean(pecas_mf, mf.OpType.Add) if len(pecas_mf) > 1 else pecas_mf[0]
    except Exception:
        return None


# Explicação simples da função acima:
# Transforma cada janela real (com sua moldura e quadradinhos) e cada porta real
# (com batente, folhas duplas e relevos) do IFC em uma peça 3D sólida de verdade,
# pronta para imprimir no detalhe e encaixar no vão da parede!


def _malha_para_manifold_seguro(
    verts_mm: np.ndarray,
    faces: np.ndarray,
    espessura_min_mm: float = 2.0,
    eh_laje_horizontal: bool = False,
) -> mf.Manifold | None:
    """
    Converte a malha 3D real de um elemento do IFC para um sólido Manifold3D 100%
    fechado (watertight), aplicando engrossamento mínimo e reparo automático.
    Para lajes/telhados horizontais, usa reconstrução exata por contorno 2D em vez
    de convex_hull para nunca perder formatos em L, U ou chanfros!
    """
    if len(verts_mm) < 4 or len(faces) < 4:
        return None

    v_adj = _garantir_espessura_minima_verts(verts_mm, espessura_min_mm)

    try:
        malha = trimesh.Trimesh(vertices=v_adj, faces=faces, process=True)
        if len(malha.faces) < 4:
            return None

        if not malha.is_watertight:
            trimesh.repair.fill_holes(malha)
        trimesh.repair.fix_normals(malha)
        if malha.volume < 0:
            malha.invert()

        mf_mesh = mf.Mesh(
            vert_properties=np.asarray(malha.vertices, dtype=np.float32),
            tri_verts=np.asarray(malha.faces, dtype=np.uint32),
        )
        sol = mf.Manifold(mf_mesh)
        if not sol.is_empty() and sol.status() == mf.Error.NoError:
            return sol
    except Exception:
        malha = None

    # Fallback exato para lajes/telhados (mantém formato L/U/chanfro sem nunca virar rampa!)
    if eh_laje_horizontal:
        m_ref = malha if malha is not None else trimesh.Trimesh(vertices=v_adj, faces=faces, process=True)
        sol_laje = _extrudar_laje_por_topo_2d(m_ref, espessura_min_mm)
        if sol_laje is not None and not sol_laje.is_empty():
            return sol_laje

    # Fallback seguro para pequenas peças convexas (pilares, barras, muretas simples)
    try:
        hull = trimesh.Trimesh(vertices=v_adj, faces=faces, process=True).convex_hull
        if hull.volume > 1.0:
            mf_mesh = mf.Mesh(
                vert_properties=np.asarray(hull.vertices, dtype=np.float32),
                tri_verts=np.asarray(hull.faces, dtype=np.uint32),
            )
            sol = mf.Manifold(mf_mesh)
            if not sol.is_empty() and sol.status() == mf.Error.NoError:
                return sol
    except Exception:
        pass

    return None


# Explicação simples da função acima:
# Pega cada parede, marquise, claraboia ou telhado do IFC, fecha qualquer
# buraquinho invisível que veio do Revit e garante um sólido 3D perfeito p/ imprimir.


def _agrupar_solidos_proximos(solidos: list[mf.Manifold], margem_mm: float = 3.0) -> list[mf.Manifold]:
    """Une peças encostadas da mesma família (ex: 2 segmentos de uma mesma claraboia) em 1 bloco só."""
    if not solidos:
        return []
    restantes = list(solidos)
    grupos: list[list[mf.Manifold]] = []

    def caixas_encostam(b1, b2, tol: float) -> bool:
        return (
            b1[0] <= b2[3] + tol and b2[0] <= b1[3] + tol
            and b1[1] <= b2[4] + tol and b2[1] <= b1[4] + tol
            and b1[2] <= b2[5] + tol and b2[2] <= b1[5] + tol
        )

    while restantes:
        atual = [restantes.pop(0)]
        mudou = True
        while mudou:
            mudou = False
            i = 0
            while i < len(restantes):
                b_cand = restantes[i].bounding_box()
                if any(caixas_encostam(g.bounding_box(), b_cand, margem_mm) for g in atual):
                    atual.append(restantes.pop(i))
                    mudou = True
                else:
                    i += 1
        grupos.append(atual)

    return [mf.Manifold.batch_boolean(g, mf.OpType.Add) if len(g) > 1 else g[0] for g in grupos]


# Explicação simples da função acima:
# Quando uma claraboia ou marquise foi desenhada no Revit em 2 metades encostadas,
# esta função junta as metades em uma única peça sólida fácil de imprimir e colar!


def gerar_pecas_maquete_3d_real(
    modelo_real: ModeloRealExtraido,
    escala_denominador: float | None = None,
    altura_desejada_cm: float | None = None,
    usar_ams_esquadrias: bool = True,
    cfg_a1: ConfigImpressoraA1 | None = None,
    cfg_maq: ConfigMaquete | None = None,
) -> ProjetoMaquetePronto:
    """
    Orquestrador v2.0 (100% fiel à geometria 3D real do IFC):
    Gera todas as peças reais prontas para a Bambu Lab A1:
      - CASCA-xx: Corpo oco do prédio com paredes externas reais, degraus de
        platibanda, faixas de ACM, barrilete e TODAS as janelas vazadas;
      - MARQ-xx: Cada marquise saliente separada (imprime plana sem suportes!);
      - CLARA-xx: Cada claraboia do telhado separada (deixa passar luz do LED!);
      - COB-xx: Cobertura real em degraus removível (acesso fácil ao LED);
      - BASE-xx: Base técnica oca com canal escondido para o cabo do LED;
      - TORRE-LED-x: Torre central vazada para enrolar a fita LED em 360°.
    """
    if cfg_a1 is None or cfg_maq is None:
        cfg_a1, cfg_maq = obter_configuracao_padrao()

    lx_m, ly_m, lz_m = modelo_real.dimensoes_m
    if altura_desejada_cm is not None and altura_desejada_cm > 0:
        escala_denominador = (lz_m * 100.0) / altura_desejada_cm
    elif escala_denominador is None:
        escala_denominador = 150.0

    fator_mm = 1000.0 / escala_denominador
    limite_peca_mm = min(cfg_a1.area_segura_x_mm, cfg_a1.area_segura_y_mm) - 12.0

    # Constrói o polígono do térreo logo no início para vazar pisos intermediários só dentro do miolo coberto!
    pts_base_mm = [(x * fator_mm, y * fator_mm) for x, y in modelo_real.poligono_base_xy_m]
    poly_terreo = Polygon(pts_base_mm)
    if not poly_terreo.is_valid:
        poly_terreo = poly_terreo.buffer(0)
    if isinstance(poly_terreo, MultiPolygon):
        poly_terreo = max(poly_terreo.geoms, key=lambda g: g.area)

    solidos_paredes: list[mf.Manifold] = []
    solidos_pisos: list[mf.Manifold] = []
    solidos_marquises: list[mf.Manifold] = []
    solidos_coberturas: list[mf.Manifold] = []
    solidos_claraboias: list[mf.Manifold] = []
    solidos_grades: list[mf.Manifold] = []
    solidos_esquadrias_itens: list[tuple[str, str, mf.Manifold]] = []
    janelas_3d_mm: list[tuple[np.ndarray, np.ndarray]] = []
    cortes_acetato: list[CorteAcetato] = []

    for elem in modelo_real.elementos:
        verts_mm = elem.vertices_m * fator_mm

        if elem.papel == "esquadria":
            vmin_mm = verts_mm.min(axis=0)
            vmax_mm = verts_mm.max(axis=0)
            ext = vmax_mm - vmin_mm
            larg_h = float(max(ext[0], ext[1]))
            alt_v = float(ext[2])
            if larg_h >= 2.2 and alt_v >= 2.2:
                # Guarda a própria malha 3D real do vidro/janela (funciona perfeito mesmo em fachadas inclinadas ou curvas!)
                janelas_3d_mm.append((verts_mm.copy(), elem.faces.copy()))
                tipo_ab = "porta" if any(k in elem.nome_ifc.upper() for k in ("PORTA", "DOOR")) else "janela"
                cortes_acetato.append(
                    CorteAcetato(
                        codigo_peca="CASCA-EXT",
                        tipo_abertura=tipo_ab,
                        largura_vao_mm=round(larg_h, 1),
                        altura_vao_mm=round(alt_v, 1),
                        largura_corte_mm=round(larg_h + 4.0, 1),
                        altura_corte_mm=round(alt_v + 4.0, 1),
                    )
                )
            continue

        if elem.papel in ("moldura_esquadria", "moldura_porta", "moldura_janela"):
            sol_esq = _converter_esquadria_para_manifold(verts_mm, elem.faces, espessura_min_mm=0.90)
            if sol_esq is not None and not sol_esq.is_empty():
                eh_porta = (elem.papel == "moldura_porta") or any(k in elem.nome_ifc.upper() for k in ("PORTA", "DOOR"))
                solidos_esquadrias_itens.append(("PORTA" if eh_porta else "JAN", elem.nome_ifc, sol_esq))
            continue

        if elem.papel == "grade":
            sol_g = _converter_grade_para_manifold(verts_mm, elem.faces, espessura_barra_mm=1.15)
            if sol_g is not None and not sol_g.is_empty():
                solidos_grades.append(sol_g)
            continue

        eh_laje = elem.papel in ("cobertura", "marquise", "laje_pavimento")
        eh_montante = any(k in elem.nome_ifc.upper() for k in ("MULLION", "MONTANTE", "PERFIL"))
        if eh_montante:
            esp_min = 1.25
        elif elem.papel in ("parede_externa", "cobertura", "laje_pavimento"):
            esp_min = 2.0
        else:
            esp_min = 1.8

        sol = _malha_para_manifold_seguro(verts_mm, elem.faces, espessura_min_mm=esp_min, eh_laje_horizontal=eh_laje)
        if sol is None:
            continue

        if elem.papel == "parede_externa":
            solidos_paredes.append(sol)
        elif elem.papel == "laje_pavimento":
            # Vaza o miolo usando o CONTORNO 2D EXATO da própria laje (nunca caixa reta!),
            # preservando 100% da borda de fachada e do forro de garagens/pilotis abertos!
            m_laje = trimesh.Trimesh(vertices=verts_mm, faces=elem.faces, process=True)
            poly_laje = _extrair_poligono_topo_2d(m_laje)
            b_laje = sol.bounding_box()
            if poly_laje is not None and not poly_laje.is_empty:
                miolo_2d = poly_laje.buffer(-15.0, join_style=2)
                miolo_terreo = poly_terreo.buffer(-12.0, join_style=2)
                if not miolo_2d.is_empty and not miolo_terreo.is_empty:
                    miolo_seguro = miolo_2d.intersection(miolo_terreo)
                    if not miolo_seguro.is_empty and miolo_seguro.area >= 400.0:
                        furo_led = poligono_shapely_para_manifold(
                            miolo_seguro, float(b_laje[2]) - 2.0, float(b_laje[5] - b_laje[2]) + 4.0
                        )
                        if not furo_led.is_empty():
                            sol = sol - furo_led
            solidos_pisos.append(sol)
        elif elem.papel == "marquise":
            solidos_marquises.append(sol)
        elif elem.papel == "cobertura":
            solidos_coberturas.append(sol)
        elif elem.papel == "claraboia":
            solidos_claraboias.append(sol)

    todas_pecas: list[PecaPronta] = []
    montagem_3d_real: dict[str, mf.Manifold] = {}

    def adicionar_pecas_divididas(
        solido_completo: mf.Manifold,
        prefixo: str,
        categoria: str,
        descricao: str,
        usar_dovetail: bool = True,
    ) -> None:
        if solido_completo.is_empty():
            return
        partes = dividir_solido_para_mesa_a1(
            solido_completo,
            limite_mm=limite_peca_mm,
            folga_mm=cfg_maq.folga_encaixe_mm,
            usar_dovetail=usar_dovetail,
        )
        for idx, parte in enumerate(partes):
            suf = f"-{chr(65 + idx)}" if len(partes) > 1 else ""
            cod = f"{prefixo}{suf}"
            b_orig = parte.bounding_box()
            origem_montada = [round(float(b_orig[0]), 2), round(float(b_orig[1]), 2), round(float(b_orig[2]), 2)]
            parte_norm, _ = normalizar_peca_na_origem(parte)
            b = parte_norm.bounding_box()
            dims = (round(float(b[3] - b[0]), 2), round(float(b[4] - b[1]), 2), round(float(b[5] - b[2]), 2))
            if max(dims[0], dims[1]) < 4.0 or parte_norm.volume() < 20.0:
                continue
            todas_pecas.append(
                PecaPronta(
                    codigo=cod,
                    categoria=categoria,
                    descricao=descricao,
                    solido_base=parte_norm,
                    dimensoes_mm=dims,
                    volume_cm3=round(float(parte_norm.volume()) / 1000.0, 2),
                    pos_montagem_info={"origem_montada_mm": origem_montada},
                )
            )

    # ==========================================================================
    # ETAPA CRÍTICA DE IMPRESSÃO 3D: ZERO SOBREPOSIÇÃO ENTRE PEÇAS!
    # Hierarquia física real (para encaixar sem bater plástico com plástico):
    #   1) BASE manda embaixo;
    #   2) COBERTURA (COB) + PISOS INTERMEDIÁRIOS (PISO) mandam sobre CASCA ->
    #      lajes se sobressaem inteiras e lisas, e pilares/paredes/montantes
    #      são cortados rente abaixo e acima de cada laje!
    #   3) CASCA + COB + PISO mandam sobre ESQUADRIAS/PORTAS, MARQUISES, GRADES e CLARABOIAS!
    #   4) TORRE-LED para antes das lajes e da cobertura (zero invasão).
    # ==========================================================================

    def _expandir_3d_sutil(sol: mf.Manifold, folga: float = 0.12) -> mf.Manifold:
        """Expande levemente um sólido nos 3 eixos (±folga) criando folga física real de encaixe sem sobreposição."""
        deslocados = [
            sol,
            sol.translate([0.0, 0.0, folga]),
            sol.translate([0.0, 0.0, -folga]),
            sol.translate([folga, 0.0, 0.0]),
            sol.translate([-folga, 0.0, 0.0]),
            sol.translate([0.0, folga, 0.0]),
            sol.translate([0.0, -folga, 0.0]),
        ]
        return mf.Manifold.batch_boolean(deslocados, mf.OpType.Add)

    # A) Constrói os sólidos-mestres na posição montada real ANTES de fatiar
    casca_real = mf.Manifold.batch_boolean(solidos_paredes, mf.OpType.Add) if solidos_paredes else mf.Manifold()
    pisos_agrupados = _agrupar_solidos_proximos(solidos_pisos, margem_mm=2.5)
    pisos_real = mf.Manifold.batch_boolean(pisos_agrupados, mf.OpType.Add) if pisos_agrupados else mf.Manifold()
    # Agrupa coberturas/terraços por nível conectado (cada degrau de telhado vira uma peça plana sem flutuar!)
    coberturas_agrupadas = _agrupar_solidos_proximos(solidos_coberturas, margem_mm=3.0)
    cobertura_real = mf.Manifold.batch_boolean(coberturas_agrupadas, mf.OpType.Add) if coberturas_agrupadas else mf.Manifold()
    grades_real = mf.Manifold.batch_boolean(solidos_grades, mf.OpType.Add) if solidos_grades else mf.Manifold()
    marquises_agrupadas = _agrupar_solidos_proximos(solidos_marquises, margem_mm=2.5)
    claraboias_agrupadas = _agrupar_solidos_proximos(solidos_claraboias, margem_mm=3.0)

    # B) Constrói a BASE TÉCNICA OCA na posição montada real (Z <= 0)
    poly_base = poly_terreo.buffer(10.0, join_style=2)
    if isinstance(poly_base, MultiPolygon):
        poly_base = max(poly_base.geoms, key=lambda g: g.area)

    alt_base = cfg_maq.altura_base_tecnica_mm
    esp_tampo = 3.2
    solido_base = poligono_shapely_para_manifold(poly_base, -alt_base, alt_base)
    cavidade_2d = poly_base.buffer(-6.0, join_style=2)
    if not cavidade_2d.is_empty:
        solido_base = solido_base - poligono_shapely_para_manifold(cavidade_2d, -alt_base - 0.5, (alt_base - esp_tampo) + 0.5)

    minx, miny, maxx, maxy = poly_base.bounds
    cx = (minx + maxx) / 2.0
    canal = mf.Manifold.cube(
        [cfg_maq.canal_fio_led_largura_mm, (maxy - miny) * 0.6, cfg_maq.canal_fio_led_altura_mm + 0.5],
        center=False,
    ).translate([cx - cfg_maq.canal_fio_led_largura_mm / 2.0, (miny + maxy) / 2.0, -alt_base - 0.5])
    solido_base = solido_base - canal

    centro_led = polylabel(poly_terreo, tolerance=1.0)
    furo_fio = mf.Manifold.cylinder(
        height=alt_base + 2.0, radius_low=6.0, circular_segments=24, center=False
    ).translate([float(centro_led.x), float(centro_led.y), -alt_base - 1.0])
    solido_base = solido_base - furo_fio

    # C) APLICA CORTES BOOLEANOS DE ZERO-SOBREPOSIÇÃO (COM FOLGA REAL DE 0,10–0,12 mm PARA ENCAIXAR!)
    # 1. A BASE apara qualquer sobra inferior da CASCA e de PISOS
    base_exp = _expandir_3d_sutil(solido_base, 0.10) if not solido_base.is_empty() else mf.Manifold()
    if not base_exp.is_empty():
        if not casca_real.is_empty():
            casca_real = casca_real - base_exp
        pisos_agrupados = [p - base_exp for p in pisos_agrupados if not (p - base_exp).is_empty()]

    # 2. A COBERTURA (COB) apara eventual toque em PISOS, e COB + PISO aparam pilares/paredes da CASCA!
    if not cobertura_real.is_empty():
        cob_exp = _expandir_3d_sutil(cobertura_real, 0.12)
        pisos_agrupados = [p - cob_exp for p in pisos_agrupados if not (p - cob_exp).is_empty()]
        if not casca_real.is_empty():
            casca_real = casca_real - cob_exp
    else:
        cob_exp = mf.Manifold()

    pisos_real = mf.Manifold.batch_boolean(pisos_agrupados, mf.OpType.Add) if pisos_agrupados else mf.Manifold()
    if not pisos_real.is_empty():
        piso_exp = _expandir_3d_sutil(pisos_real, 0.12)
        if not casca_real.is_empty():
            casca_real = casca_real - piso_exp
    else:
        piso_exp = mf.Manifold()

    casca_exp = _expandir_3d_sutil(casca_real, 0.10) if not casca_real.is_empty() else mf.Manifold()

    # 3. CASCA + COBERTURA + PISOS + BASE aparam TODAS AS PORTAS e JANELAS 3D em uma única passada ultrarrápida!
    esquadrias_limpas: list[tuple[str, str, mf.Manifold]] = []
    if solidos_esquadrias_itens:
        esquadrias_todas = (
            mf.Manifold.batch_boolean([it[2] for it in solidos_esquadrias_itens], mf.OpType.Add)
            if len(solidos_esquadrias_itens) > 1
            else solidos_esquadrias_itens[0][2]
        )
        if not casca_exp.is_empty():
            esquadrias_todas = esquadrias_todas - casca_exp
        if not cob_exp.is_empty():
            esquadrias_todas = esquadrias_todas - cob_exp
        if not piso_exp.is_empty():
            esquadrias_todas = esquadrias_todas - piso_exp
        if not base_exp.is_empty():
            esquadrias_todas = esquadrias_todas - base_exp

        # Recorta cada porta/janela individual da malha limpa (instantâneo via interseção com sua caixa 3D!)
        if not esquadrias_todas.is_empty():
            # Evita dupla contagem caso duas esquadrias encostem: subtrai o que já foi extraído
            resto_esq = esquadrias_todas
            for tipo_e, nome_e, sol_e in solidos_esquadrias_itens:
                be = sol_e.bounding_box()
                caixa = mf.Manifold.cube(
                    [(be[3] - be[0]) + 0.4, (be[4] - be[1]) + 0.4, (be[5] - be[2]) + 0.4],
                    center=False,
                ).translate([be[0] - 0.2, be[1] - 0.2, be[2] - 0.2])
                e_limpa = resto_esq ^ caixa
                if not e_limpa.is_empty() and e_limpa.volume() >= 15.0:
                    esquadrias_limpas.append((tipo_e, nome_e, e_limpa))
                    resto_esq = resto_esq - caixa

    # 4. CASCA + COBERTURA + PISOS aparam as GRADES (pousam rente no terraço sem invadir a laje!)
    if not grades_real.is_empty():
        if not cob_exp.is_empty():
            grades_real = grades_real - cob_exp
        if not piso_exp.is_empty():
            grades_real = grades_real - piso_exp
        if not casca_exp.is_empty():
            grades_real = grades_real - casca_exp

    # 5. CASCA + COBERTURA + PISOS aparam cada MARQUISE e cada CLARABOIA
    marquises_limpas = []
    for marq in marquises_agrupadas:
        m_limpa = marq
        if not casca_exp.is_empty():
            m_limpa = m_limpa - casca_exp
        if not cob_exp.is_empty():
            m_limpa = m_limpa - cob_exp
        if not piso_exp.is_empty():
            m_limpa = m_limpa - piso_exp
        if not m_limpa.is_empty() and m_limpa.volume() >= 25.0:
            marquises_limpas.append(m_limpa)

    claraboias_limpas = []
    for clara in claraboias_agrupadas:
        c_limpa = clara
        if not cob_exp.is_empty():
            c_limpa = c_limpa - cob_exp
        if not casca_exp.is_empty():
            c_limpa = c_limpa - casca_exp
        if not c_limpa.is_empty() and c_limpa.volume() >= 25.0:
            claraboias_limpas.append(c_limpa)

    # D) Agora divide e registra todas as peças finais (já 100% livres de sobreposição e apoiadas na mesa!)
    # 1. CASCA EXTERNA REAL (paredes + fachadas-cortina de TODOS os andares + pilares aparados rente às lajes!)
    if not casca_real.is_empty():
        montagem_3d_real["casca"] = casca_real
        adicionar_pecas_divididas(
            casca_real,
            "CASCA",
            "fachada",
            "Módulo real da casca externa (paredes + fachadas-cortina de todos os andares, zero sobreposição)",
            usar_dovetail=True,
        )

    # 1B. PISOS INTERMEDIÁRIOS EXPOSTOS (cada nível de piso vira uma peça plana sem suporte!)
    if pisos_agrupados:
        montagem_3d_real["pisos"] = pisos_real
        for idx_p, sol_p in enumerate(pisos_agrupados, start=1):
            pref_p = f"PISO-{idx_p:02d}" if len(pisos_agrupados) > 1 else "PISO"
            adicionar_pecas_divididas(
                sol_p,
                pref_p,
                "piso",
                f"Laje de piso intermediário #{idx_p} contínua na fachada (miolo vazado p/ LED — imprime plana!)",
                usar_dovetail=True,
            )

    # 1C. PORTAS E ESQUADRIAS 3D INDIVIDUAIS (cada porta e janela apoia direto na mesa Z=0 sem flutuar!)
    if esquadrias_limpas:
        montagem_3d_real["esquadrias"] = (
            mf.Manifold.batch_boolean([e[2] for e in esquadrias_limpas], mf.OpType.Add)
            if len(esquadrias_limpas) > 1
            else esquadrias_limpas[0][2]
        )
        cont_porta = 0
        cont_jan = 0
        for tipo_e, nome_e, sol_e in esquadrias_limpas:
            if tipo_e == "PORTA":
                cont_porta += 1
                cod_e = f"PORTA-{cont_porta:02d}"
                desc_e = f"Porta externa real #{cont_porta} ({nome_e[:32]}) — imprime apoiada na mesa e encaixa no vão"
            else:
                cont_jan += 1
                cod_e = f"JAN-{cont_jan:02d}"
                desc_e = f"Esquadria de janela externa #{cont_jan} ({nome_e[:32]}) — moldura + pinázios 3D reais"
            adicionar_pecas_divididas(sol_e, cod_e, "esquadria", desc_e, usar_dovetail=False)

    # 2. MARQUISES SALIENTES SEPARADAS
    if marquises_limpas:
        montagem_3d_real["marquises"] = mf.Manifold.batch_boolean(marquises_limpas, mf.OpType.Add)
        for idx_m, marq in enumerate(marquises_limpas, start=1):
            adicionar_pecas_divididas(
                marq,
                f"MARQ-{idx_m:02d}",
                "marquise",
                f"Marquise saliente #{idx_m} (peça separada sem suporte, aparada rente à fachada)",
                usar_dovetail=True,
            )

    # 3. CLARABOIAS SEPARADAS
    if claraboias_limpas:
        montagem_3d_real["claraboias"] = mf.Manifold.batch_boolean(claraboias_limpas, mf.OpType.Add)
        for idx_c, clara in enumerate(claraboias_limpas, start=1):
            adicionar_pecas_divididas(
                clara,
                f"CLARA-{idx_c:02d}",
                "claraboia",
                f"Claraboia de telhado #{idx_c} (encaixa sobre a cobertura c/ acetato fosco p/ luz LED)",
                usar_dovetail=False,
            )

    # 4. COBERTURA REAL REMOVÍVEL + TERRAÇOS EXPOSTOS (separados por nível: CADA laje imprime plana s/ suporte!)
    if coberturas_agrupadas:
        montagem_3d_real["cobertura"] = cobertura_real
        # Ordena do terraço mais baixo até o telhado mais alto
        cobs_ord = sorted(coberturas_agrupadas, key=lambda s: float(s.bounding_box()[2]))
        for idx_cb, sol_cb in enumerate(cobs_ord, start=1):
            pref_cb = f"COB-{idx_cb:02d}" if len(cobs_ord) > 1 else "COB"
            adicionar_pecas_divididas(
                sol_cb,
                pref_cb,
                "cobertura",
                f"Laje de cobertura / terraço nível #{idx_cb} (contínua por cima, imprime plana e removível)",
                usar_dovetail=True,
            )

    # 4B. GRADES E GUARDA-CORPOS EXTERNOS (pousam rente no terraço sem invadir a laje!)
    if not grades_real.is_empty():
        montagem_3d_real["grades"] = grades_real
        adicionar_pecas_divididas(
            grades_real,
            "GRADE",
            "grade",
            "Guarda-corpos/grades externas do terraço e sacadas (aparadas rente à laje, barras >= 1,15 mm)",
            usar_dovetail=False,
        )

    # 5. BASE TÉCNICA OCA
    montagem_3d_real["base"] = solido_base
    adicionar_pecas_divididas(
        solido_base,
        "BASE",
        "base",
        "Base técnica oca de exposição (aba elegante + túnel oculto p/ cabo do LED)",
        usar_dovetail=True,
    )

    # 6. TORRE CENTRAL DE LED (recortada automaticamente se tocar cobertura, pisos ou casca — zero colisão!)
    alt_interna_mm = max(25.0, (lz_m * fator_mm) * 0.68)
    torres = construir_torre_led(alt_interna_mm, cfg_maq)
    if torres:
        z_cursor = 0.2
        torres_pos = []
        torres_limpas = []
        for t in torres:
            b_t = t.solido_base.bounding_box()
            tx = float(centro_led.x) - (b_t[3] - b_t[0]) / 2.0
            ty = float(centro_led.y) - (b_t[4] - b_t[1]) / 2.0
            sol_t_pos = t.solido_base.translate([tx, ty, z_cursor])
            if not cobertura_real.is_empty():
                sol_t_pos = sol_t_pos - _expandir_3d_sutil(cobertura_real, 0.2)
            if not pisos_real.is_empty():
                sol_t_pos = sol_t_pos - _expandir_3d_sutil(pisos_real, 0.2)
            if not casca_real.is_empty():
                sol_t_pos = sol_t_pos - _expandir_3d_sutil(casca_real, 0.15)
            if not sol_t_pos.is_empty() and sol_t_pos.volume() >= 20.0:
                b_orig = sol_t_pos.bounding_box()
                t.pos_montagem_info = {"origem_montada_mm": [round(float(b_orig[0]), 2), round(float(b_orig[1]), 2), round(float(b_orig[2]), 2)]}
                t_norm, _ = normalizar_peca_na_origem(sol_t_pos)
                t.solido_base = t_norm
                bn = t_norm.bounding_box()
                t.dimensoes_mm = (round(float(bn[3] - bn[0]), 2), round(float(bn[4] - bn[1]), 2), round(float(bn[5] - bn[2]), 2))
                t.volume_cm3 = round(float(t_norm.volume()) / 1000.0, 2)
                torres_pos.append(sol_t_pos)
                torres_limpas.append(t)
            z_cursor += float(b_t[5] - b_t[2])
        if torres_pos:
            montagem_3d_real["torre_led"] = (
                mf.Manifold.batch_boolean(torres_pos, mf.OpType.Add) if len(torres_pos) > 1 else torres_pos[0]
            )
        todas_pecas.extend(torres_limpas)

    dim_cm = (
        round((lx_m * fator_mm) / 10.0, 1),
        round((ly_m * fator_mm) / 10.0, 1),
        round((lz_m * fator_mm) / 10.0, 1),
    )

    return ProjetoMaquetePronto(
        nome_projeto=Path(modelo_real.arquivo_origem).stem,
        escala_denominador=round(escala_denominador, 2),
        usar_ams_esquadrias=usar_ams_esquadrias,
        dimensoes_maquete_cm=dim_cm,
        pecas=todas_pecas,
        cortes_acetato=cortes_acetato,
        montagem_3d_real=montagem_3d_real,
        janelas_3d_mm=janelas_3d_mm,
    )


# Explicação simples da função acima:
# É o novo engenheiro v2.0: pega a geometria 3D verdadeira do IFC (paredes
# externas, platibandas em degrau, marquises, claraboias e cobertura), garante
# espessura mínima imprimível de 2 mm, deixa o miolo 100% oco para o LED e divide
# tudo com encaixes rabo-de-andorinha para caber perfeito na Bambu Lab A1!


# ==============================================================================
# EVOLUÇÃO v3.0 — MODO 2: ENGENHARIA DE PAVIMENTOS EMPILHÁVEIS COM INTERIOR
# (Cada andar vira uma bandeja imprimível completa com laje inteira + paredes
#  externas/internas + escadas + portas + móveis/aparelhos, levantável com a mão!)
# ==============================================================================


def _converter_movel_para_manifold(
    verts_mm: np.ndarray,
    faces: np.ndarray,
    espessura_min_mm: float = 0.90,
) -> mf.Manifold | None:
    """
    Converte móveis, equipamentos de academia (esteiras, elípticos, Pilates),
    cadeiras, mesas e louças sanitárias em sólidos 100% fechados e imprimíveis:
    1) Separa cada peça em suas sub-partes conectadas (base, encosto, postes, painel);
    2) Descarta micro-parafusos/molas invisíveis (< 1,0 mm na escala);
    3) Engrossa hastes finas para >= 0,90 mm (bico 0,4 mm);
    4) Simplifica sub-partes curvas muito densas (> 80 triângulos) pelo envoltório
       convexo de cada sub-parte — preservando a silhueta fiel de cada esteira,
       cama de Pilates ou vaso sanitário sem travar o fatiador nem o navegador!
    """
    try:
        componentes = _separar_componentes_malha(verts_mm, faces)
        if not componentes:
            return None

        # Limita a no máximo 32 sub-partes maiores por móvel (evita famílias Revit com 200 parafusos)
        componentes.sort(key=lambda c: float(np.prod(np.maximum(c[0].max(axis=0) - c[0].min(axis=0), 0.1))), reverse=True)
        pecas_mf: list[mf.Manifold] = []

        for v, f in componentes[:32]:
            if len(v) < 4 or len(f) < 4:
                continue
            ext = v.max(axis=0) - v.min(axis=0)
            if float(ext.max()) < 1.0:
                continue
            v_eng = _garantir_espessura_minima_verts(v, espessura_min_mm)

            sol = None
            # Sub-partes simples (<= 80 faces) vão diretas; sub-partes super densas usam hull da sub-parte (100% fechado e leve!)
            if len(f) <= 80:
                sol = _malha_para_manifold_seguro(v_eng, f, espessura_min_mm=espessura_min_mm, eh_laje_horizontal=False)
            if sol is None:
                try:
                    hull = trimesh.Trimesh(vertices=v_eng, faces=f, process=True).convex_hull
                    if hull.volume > 0.2:
                        sol_h = mf.Manifold(
                            mf.Mesh(
                                vert_properties=np.asarray(hull.vertices, dtype=np.float32),
                                tri_verts=np.asarray(hull.faces, dtype=np.uint32),
                            )
                        )
                        if not sol_h.is_empty() and sol_h.status() == mf.Error.NoError:
                            sol = sol_h
                except Exception:
                    sol = None

            if sol is not None and not sol.is_empty():
                pecas_mf.append(sol)

        if not pecas_mf:
            return None
        return mf.Manifold.batch_boolean(pecas_mf, mf.OpType.Add) if len(pecas_mf) > 1 else pecas_mf[0]
    except Exception:
        return None


# Explicação simples da função acima:
# Pega móveis e equipamentos complexos do Revit (esteiras, camas de Pilates,
# cadeiras, mesas, vasos sanitários) e os transforma em miniaturas 3D limpas,
# sólidas, leves e grossas o bastante (>= 0,90 mm) para a Bambu A1 imprimir firme!


def gerar_pecas_maquete_com_interior(
    modelo_real: ModeloRealExtraido,
    escala_denominador: float | None = None,
    altura_desejada_cm: float | None = None,
    usar_ams_esquadrias: bool = True,
    cfg_a1: ConfigImpressoraA1 | None = None,
    cfg_maq: ConfigMaquete | None = None,
) -> ProjetoMaquetePronto:
    """
    Orquestrador v3.0 (Modo 2 — Pavimentos Empilháveis com Interior Completo):
    Constrói bandejas 3D empilháveis e desmontáveis com a mão:
      - BASE-xx: Base técnica de exposição sob o térreo;
      - PAV-01-xx (Térreo): Piso inteiro + paredes externas/internas + recepção +
        banheiros + escada + portas/janelas;
      - PAV-02-xx (2º Pavimento): Laje inteira do 2º andar + paredes + pele de vidro +
        estúdio de Pilates + banheiros + escada (imprime plana a partir da laje!);
      - PAV-03-xx (3º Pavimento): Terraço + grades + academia (esteiras/elípticos) +
        pele de vidro + paredes (imprime plana a partir da laje!);
      - COB-xx (Cobertura Removível): Tampa do topo que levanta com a mão!
    Garante 0,0 mm³ de sobreposição entre todos os pavimentos e <= 228 mm por peça!
    """
    if cfg_a1 is None or cfg_maq is None:
        cfg_a1, cfg_maq = obter_configuracao_padrao()

    lx_m, ly_m, lz_m = modelo_real.dimensoes_m
    if altura_desejada_cm is not None and altura_desejada_cm > 0:
        escala_denominador = (lz_m * 100.0) / altura_desejada_cm
    elif escala_denominador is None:
        escala_denominador = 100.0

    fator_mm = 1000.0 / escala_denominador
    limite_peca_mm = min(cfg_a1.area_segura_x_mm, cfg_a1.area_segura_y_mm) - 12.0

    pts_base_mm = [(x * fator_mm, y * fator_mm) for x, y in modelo_real.poligono_base_xy_m]
    poly_terreo = Polygon(pts_base_mm)
    if not poly_terreo.is_valid:
        poly_terreo = poly_terreo.buffer(0)
    if isinstance(poly_terreo, MultiPolygon):
        poly_terreo = max(poly_terreo.geoms, key=lambda g: g.area)

    # 1. Converte todos os elementos reais do IFC para sólidos Manifold3D
    itens_solidos: list[tuple[str, mf.Manifold, float, float]] = []
    solidos_mob_visual: list[mf.Manifold] = []
    janelas_3d_mm: list[tuple[np.ndarray, np.ndarray]] = []
    cortes_acetato: list[CorteAcetato] = []

    for elem in modelo_real.elementos:
        verts_mm = elem.vertices_m * fator_mm

        if elem.papel == "esquadria":
            vmin_mm = verts_mm.min(axis=0)
            vmax_mm = verts_mm.max(axis=0)
            ext = vmax_mm - vmin_mm
            larg_h = float(max(ext[0], ext[1]))
            alt_v = float(ext[2])
            if larg_h >= 2.2 and alt_v >= 2.2:
                janelas_3d_mm.append((verts_mm.copy(), elem.faces.copy()))
                tipo_ab = "porta" if any(k in elem.nome_ifc.upper() for k in ("PORTA", "DOOR")) else "janela"
                cortes_acetato.append(
                    CorteAcetato(
                        codigo_peca="FACHADA-INT",
                        tipo_abertura=tipo_ab,
                        largura_vao_mm=round(larg_h, 1),
                        altura_vao_mm=round(alt_v, 1),
                        largura_corte_mm=round(larg_h + 4.0, 1),
                        altura_corte_mm=round(alt_v + 4.0, 1),
                    )
                )
            continue

        sol = None
        if elem.papel == "mobiliario":
            sol = _converter_movel_para_manifold(verts_mm, elem.faces, espessura_min_mm=0.90)
        elif elem.papel in ("moldura_porta", "moldura_janela", "moldura_esquadria"):
            sol = _converter_esquadria_para_manifold(verts_mm, elem.faces, espessura_min_mm=0.85)
        elif elem.papel == "grade":
            sol = _converter_grade_para_manifold(verts_mm, elem.faces, espessura_barra_mm=1.10)
        elif elem.papel == "escada":
            sol = _converter_grade_para_manifold(verts_mm, elem.faces, espessura_barra_mm=1.05)
        else:
            eh_laje = elem.papel in ("laje_estrutural", "piso_interno", "cobertura")
            eh_montante = any(k in elem.nome_ifc.upper() for k in ("MULLION", "MONTANTE", "PERFIL"))
            esp_min = 1.20 if eh_montante else (1.80 if elem.papel == "parede_completa" else 1.60)
            sol = _malha_para_manifold_seguro(verts_mm, elem.faces, espessura_min_mm=esp_min, eh_laje_horizontal=eh_laje)

        if sol is None or sol.is_empty():
            continue

        b = sol.bounding_box()
        itens_solidos.append((elem.papel, sol, float(b[2]), float(b[5])))
        if elem.papel in ("mobiliario", "escada"):
            solidos_mob_visual.append(sol)

    # 2. Constrói a BASE TÉCNICA DE EXPOSIÇÃO sob Z = -0,10 mm (garantindo folga física sob o PAV-01!)
    poly_base = poly_terreo.buffer(10.0, join_style=2)
    if isinstance(poly_base, MultiPolygon):
        poly_base = max(poly_base.geoms, key=lambda g: g.area)

    alt_base = cfg_maq.altura_base_tecnica_mm
    esp_tampo = 3.2
    solido_base = poligono_shapely_para_manifold(poly_base, -alt_base - 0.12, alt_base)
    cavidade_2d = poly_base.buffer(-6.0, join_style=2)
    if not cavidade_2d.is_empty:
        solido_base = solido_base - poligono_shapely_para_manifold(
            cavidade_2d, -alt_base - 0.62, (alt_base - esp_tampo) + 0.5
        )

    # 3. Prepara helper para dividir e registrar peças dentro do limite seguro da Bambu Lab A1
    todas_pecas: list[PecaPronta] = []
    montagem_3d_real: dict[str, mf.Manifold] = {}

    def adicionar_pecas_divididas(
        solido_completo: mf.Manifold,
        prefixo: str,
        categoria: str,
        descricao: str,
        usar_dovetail: bool = True,
    ) -> None:
        if solido_completo.is_empty():
            return
        partes = dividir_solido_para_mesa_a1(
            solido_completo,
            limite_mm=limite_peca_mm,
            folga_mm=cfg_maq.folga_encaixe_mm,
            usar_dovetail=usar_dovetail,
        )
        for idx, parte in enumerate(partes):
            suf = f"-{chr(65 + idx)}" if len(partes) > 1 else ""
            cod = f"{prefixo}{suf}"
            b_orig = parte.bounding_box()
            origem_montada = [round(float(b_orig[0]), 2), round(float(b_orig[1]), 2), round(float(b_orig[2]), 2)]
            parte_norm, _ = normalizar_peca_na_origem(parte)
            b = parte_norm.bounding_box()
            dims = (round(float(b[3] - b[0]), 2), round(float(b[4] - b[1]), 2), round(float(b[5] - b[2]), 2))
            if max(dims[0], dims[1]) < 4.0 or parte_norm.volume() < 20.0:
                continue
            todas_pecas.append(
                PecaPronta(
                    codigo=cod,
                    categoria=categoria,
                    descricao=descricao,
                    solido_base=parte_norm,
                    dimensoes_mm=dims,
                    volume_cm3=round(float(parte_norm.volume()) / 1000.0, 2),
                    pos_montagem_info={"origem_montada_mm": origem_montada},
                )
            )

    # 4. Monta CADA PAVIMENTO EMPILHÁVEL (PAV-01, PAV-02, PAV-03... + COB) com corte exato em Z e folga de 0,12 mm!
    niveis = modelo_real.niveis_pavimentos_m or [("Pavimento 1", 0.0, lz_m + 0.05)]
    max_xy = max(lx_m, ly_m) * fator_mm + 80.0
    folga_z = 0.12

    for idx_n, (nome_n, z0_m, z1_m) in enumerate(niveis):
        eh_cob = nome_n.upper().startswith("COBERTURA")
        z0_mm = float(z0_m * fator_mm)
        z1_mm = float(z1_m * fator_mm)
        eh_ultimo = (idx_n == len(niveis) - 1)
        z_teto_corte = (z1_mm + 5.0) if eh_ultimo else (z1_mm - folga_z)
        alt_faixa = max(1.0, z_teto_corte - z0_mm)

        caixa_faixa = mf.Manifold.cube([max_xy * 2.0, max_xy * 2.0, alt_faixa], center=False).translate(
            [-max_xy * 0.5, -max_xy * 0.5, z0_mm]
        )

        sols_faixa: list[mf.Manifold] = []

        # No Térreo (Pavimento 1), inclui placa de piso contínua de 2,2 mm para todos os móveis/paredes ficarem presos na bandeja!
        if idx_n == 0 and not eh_cob:
            piso_terreo = poligono_shapely_para_manifold(poly_terreo, z0_mm, 2.2)
            if not piso_terreo.is_empty():
                sols_faixa.append(piso_terreo)

        for _, sol_it, sz0, sz1 in itens_solidos:
            if sz1 <= z0_mm + 0.05 or sz0 >= z_teto_corte - 0.05:
                continue
            sols_faixa.append(sol_it)

        if not sols_faixa:
            continue

        uniao_bruta = mf.Manifold.batch_boolean(sols_faixa, mf.OpType.Add) if len(sols_faixa) > 1 else sols_faixa[0]
        bandeja = uniao_bruta ^ caixa_faixa
        if bandeja.is_empty() or bandeja.volume() < 30.0:
            continue

        if eh_cob:
            chave_m = "cobertura"
            prefixo = "COB"
            cat = "cobertura"
            desc = "Cobertura removível do topo (levanta com a mão para ver o último pavimento!)"
        else:
            num_pav = idx_n + 1
            chave_m = f"pavimento_{num_pav}"
            prefixo = f"PAV-{num_pav:02d}"
            cat = f"pavimento_{min(num_pav, 4)}"
            desc = (
                f"{nome_n} completo empilhável (laje inteira + paredes externas/internas + "
                f"escadas + portas + móveis/aparelhos fundidos na bandeja — zero sobreposição)"
            )

        montagem_3d_real[chave_m] = bandeja
        adicionar_pecas_divididas(bandeja, prefixo, cat, desc, usar_dovetail=True)

    # Salva referência visual do mobiliário/escadas apenas para destacar nos renders 2D estáticos
    if solidos_mob_visual:
        montagem_3d_real["_mobiliario_destaque"] = (
            mf.Manifold.batch_boolean(solidos_mob_visual, mf.OpType.Add)
            if len(solidos_mob_visual) > 1
            else solidos_mob_visual[0]
        )

    # 5. Registra a BASE TÉCNICA DE EXPOSIÇÃO
    montagem_3d_real["base"] = solido_base
    adicionar_pecas_divididas(
        solido_base,
        "BASE",
        "base",
        "Base técnica oca de exposição (suporta todos os pavimentos empilháveis)",
        usar_dovetail=True,
    )

    dim_cm = (
        round((lx_m * fator_mm) / 10.0, 1),
        round((ly_m * fator_mm) / 10.0, 1),
        round((lz_m * fator_mm) / 10.0, 1),
    )

    return ProjetoMaquetePronto(
        nome_projeto=f"{Path(modelo_real.arquivo_origem).stem}_com_interior",
        escala_denominador=round(escala_denominador, 2),
        usar_ams_esquadrias=usar_ams_esquadrias,
        dimensoes_maquete_cm=dim_cm,
        pecas=todas_pecas,
        cortes_acetato=cortes_acetato,
        montagem_3d_real=montagem_3d_real,
        janelas_3d_mm=janelas_3d_mm,
        com_interior=True,
    )


# Explicação simples da função acima:
# É o engenheiro v3.0 do Modo 2 (com interior completo): fatia o prédio inteiro em
# bandejas empilháveis por andar (PAV-01, PAV-02, PAV-03 e COB), onde cada andar já
# sai com piso inteiro, paredes internas/externas, escadas, portas e móveis fundidos,
# sem encostar um andar no outro (0,0 mm³ de colisão) e cabendo na mesa da Bambu A1!
