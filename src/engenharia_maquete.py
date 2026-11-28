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
from shapely.algorithms.polylabel import polylabel
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.ops import unary_union

from src.config import ConfigImpressoraA1, ConfigMaquete, obter_configuracao_padrao
from src.divisor_pecas import (
    dividir_solido_para_mesa_a1,
    gerar_texto_baixo_relevo,
)
from src.extrator_envoltoria import EnvoltoriaExtraida, SegmentoFachada, VolumePavimento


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
