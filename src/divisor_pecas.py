"""
================================================================================
ARQUIVO: src/divisor_pecas.py
PARA QUE SERVE:
    A mesa da Bambu Lab A1 tem área útil segura de 240 x 240 mm. Quando uma
    fachada, um anel interno, a base ou a cobertura da maquete é maior que
    240 mm (por exemplo, um prédio de 80 cm de altura ou uma fachada de 45 cm),
    este arquivo entra em ação para dividir a peça de forma inteligente:

    1) Escolhe pontos de corte que EVITAM passar no meio de janelas ou portas.
    2) Em cada linha de corte, cria automaticamente um encaixe tipo
       "rabo-de-andorinha" (dovetail, igual peça de quebra-cabeça) com a folga
       calibrada (padrão 0,20 mm) para as partes travarem retas antes de colar.
    3) Grava um código discreto em baixo-relevo (ex: V1-F01A) no lado de dentro
       de cada peça para você nunca confundir onde cada pedaço vai na montagem.
================================================================================
"""

from __future__ import annotations

import math
import manifold3d as mf
import numpy as np
from shapely.geometry import Polygon


# Mini fonte vetorial simples (segmentos em grade 0..1 x 0..1) para gravar códigos no verso das peças
GLIFOS_VETORIAIS: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "0": [((0, 0), (1, 0)), ((1, 0), (1, 1)), ((1, 1), (0, 1)), ((0, 1), (0, 0))],
    "1": [((0.5, 0), (0.5, 1)), ((0.2, 0.8), (0.5, 1))],
    "2": [((0, 1), (1, 1)), ((1, 1), (1, 0.5)), ((1, 0.5), (0, 0.5)), ((0, 0.5), (0, 0)), ((0, 0), (1, 0))],
    "3": [((0, 1), (1, 1)), ((1, 1), (1, 0)), ((0, 0.5), (1, 0.5)), ((0, 0), (1, 0))],
    "4": [((0, 1), (0, 0.5)), ((0, 0.5), (1, 0.5)), ((1, 1), (1, 0))],
    "5": [((1, 1), (0, 1)), ((0, 1), (0, 0.5)), ((0, 0.5), (1, 0.5)), ((1, 0.5), (1, 0)), ((1, 0), (0, 0))],
    "6": [((1, 1), (0, 1)), ((0, 1), (0, 0)), ((0, 0), (1, 0)), ((1, 0), (1, 0.5)), ((1, 0.5), (0, 0.5))],
    "7": [((0, 1), (1, 1)), ((1, 1), (0.3, 0))],
    "8": [((0, 0), (1, 0)), ((1, 0), (1, 1)), ((1, 1), (0, 1)), ((0, 1), (0, 0)), ((0, 0.5), (1, 0.5))],
    "9": [((0, 0), (1, 0)), ((1, 0), (1, 1)), ((1, 1), (0, 1)), ((0, 1), (0, 0.5)), ((0, 0.5), (1, 0.5))],
    "A": [((0, 0), (0.5, 1)), ((0.5, 1), (1, 0)), ((0.2, 0.4), (0.8, 0.4))],
    "B": [((0, 0), (0, 1)), ((0, 1), (0.8, 1)), ((0.8, 1), (0.8, 0.55)), ((0, 0.5), (0.9, 0.5)), ((0.9, 0.5), (0.9, 0)), ((0.9, 0), (0, 0))],
    "C": [((1, 1), (0, 1)), ((0, 1), (0, 0)), ((0, 0), (1, 0))],
    "D": [((0, 0), (0, 1)), ((0, 1), (0.7, 1)), ((0.7, 1), (1, 0.7)), ((1, 0.7), (1, 0.3)), ((1, 0.3), (0.7, 0)), ((0.7, 0), (0, 0))],
    "E": [((1, 1), (0, 1)), ((0, 1), (0, 0)), ((0, 0), (1, 0)), ((0, 0.5), (0.8, 0.5))],
    "F": [((1, 1), (0, 1)), ((0, 1), (0, 0)), ((0, 0.5), (0.8, 0.5))],
    "G": [((1, 1), (0, 1)), ((0, 1), (0, 0)), ((0, 0), (1, 0)), ((1, 0), (1, 0.45)), ((1, 0.45), (0.5, 0.45))],
    "H": [((0, 0), (0, 1)), ((1, 0), (1, 1)), ((0, 0.5), (1, 0.5))],
    "L": [((0, 1), (0, 0)), ((0, 0), (1, 0))],
    "M": [((0, 0), (0, 1)), ((0, 1), (0.5, 0.4)), ((0.5, 0.4), (1, 1)), ((1, 1), (1, 0))],
    "N": [((0, 0), (0, 1)), ((0, 1), (1, 0)), ((1, 0), (1, 1))],
    "P": [((0, 0), (0, 1)), ((0, 1), (1, 1)), ((1, 1), (1, 0.5)), ((1, 0.5), (0, 0.5))],
    "R": [((0, 0), (0, 1)), ((0, 1), (1, 1)), ((1, 1), (1, 0.5)), ((1, 0.5), (0, 0.5)), ((0.4, 0.5), (1, 0))],
    "S": [((1, 1), (0, 1)), ((0, 1), (0, 0.5)), ((0, 0.5), (1, 0.5)), ((1, 0.5), (1, 0)), ((1, 0), (0, 0))],
    "T": [((0, 1), (1, 1)), ((0.5, 1), (0.5, 0))],
    "V": [((0, 1), (0.5, 0)), ((0.5, 0), (1, 1))],
    "-": [((0.15, 0.5), (0.85, 0.5))],
}


def escolher_cortes_inteligentes(
    comprimento_mm: float,
    limite_peca_mm: float = 228.0,
    zonas_proibidas: list[tuple[float, float]] | None = None,
) -> list[float]:
    """
    Decide onde cortar uma peça longa (em mm) para que cada pedaço caiba com
    folga na mesa da Bambu A1, evitando cortar no meio de janelas/portas.
    """
    if comprimento_mm <= limite_peca_mm:
        return []

    zonas = zonas_proibidas or []
    num_partes = int(math.ceil(comprimento_mm / limite_peca_mm))
    cortes: list[float] = []
    inicio_atual = 0.0

    for i in range(1, num_partes):
        alvo = comprimento_mm * (i / num_partes)
        # Limites seguros para garantir que nem o pedaço atual nem o restante excedam o limite
        min_x = max(inicio_atual + 25.0, comprimento_mm - (num_partes - i) * limite_peca_mm + 4.0)
        max_x = min(inicio_atual + limite_peca_mm - 4.0, comprimento_mm - 25.0)

        if min_x >= max_x:
            cortes.append(round(alvo, 2))
            inicio_atual = alvo
            continue

        # Testa vários pontos candidatos próximos ao alvo e prefere um que esteja FORA de qualquer janela
        candidatos = np.linspace(min_x, max_x, 61)
        melhor_x = alvo
        melhor_nota = -1e9

        for x in candidatos:
            # Distância até a janela mais próxima (negativa se cair dentro de uma janela!)
            dist_min_zona = 999.0
            for z0, z1 in zonas:
                if z0 <= x <= z1:
                    dist_min_zona = -min(x - z0, z1 - x)
                    break
                dist_min_zona = min(dist_min_zona, abs(x - z0), abs(x - z1))

            # Penaliza muito cair dentro de janela; fora de janela, prefere ficar perto do corte central
            if dist_min_zona < 0:
                nota = -1000.0 + dist_min_zona * 10.0 - abs(x - alvo) * 0.2
            else:
                bonus_margem = min(dist_min_zona, 12.0) * 5.0
                nota = bonus_margem - abs(x - alvo) * 0.3

            if nota > melhor_nota:
                melhor_nota = nota
                melhor_x = float(x)

        cortes.append(round(melhor_x, 2))
        inicio_atual = melhor_x

    return cortes


# Explicação simples da função acima:
# Se uma fachada tiver 45 cm (450 mm), ela não cabe de uma vez na mesa de 240 mm.
# Esta função procura o melhor lugar para dividi-la em 2 partes desviando de todas as janelas.


def criar_poligono_dovetail(
    centro_x: float,
    centro_y: float,
    eixo_corte: str,
    profundidade: float = 6.0,
    pescoco: float = 7.0,
    cabeca: float = 10.5,
    folga: float = 0.0,
) -> list[tuple[float, float]]:
    """
    Gera os pontos 2D de um dente rabo-de-andorinha (trapézio) centrado na linha de corte.
    Se folga > 0, expande ligeiramente o dente para cavar o encaixe fêmea com folga calibrada.
    """
    p = profundidade + folga
    meio_pescoco = (pescoco / 2.0) + folga
    meio_cabeca = (cabeca / 2.0) + folga

    if eixo_corte == "x":
        # Corte vertical em X = centro_x; o dente projeta para a direita (+X)
        return [
            (centro_x - 0.8, centro_y - meio_pescoco),
            (centro_x, centro_y - meio_pescoco),
            (centro_x + p, centro_y - meio_cabeca),
            (centro_x + p, centro_y + meio_cabeca),
            (centro_x, centro_y + meio_pescoco),
            (centro_x - 0.8, centro_y + meio_pescoco),
        ]
    else:
        # Corte horizontal em Y = centro_y; o dente projeta para cima (+Y)
        return [
            (centro_x - meio_pescoco, centro_y - 0.8),
            (centro_x - meio_pescoco, centro_y),
            (centro_x - meio_cabeca, centro_y + p),
            (centro_x + meio_cabeca, centro_y + p),
            (centro_x + meio_pescoco, centro_y),
            (centro_x + meio_pescoco, centro_y - 0.8),
        ]


# Explicação simples da função acima:
# Desenha o formato de trapézio ("rabo de andorinha") do encaixe entre duas metades
# de uma mesma peça, já somando a folga de 0,20 mm no lado que recebe o encaixe.


def extrudar_poligono_2d(pontos_xy: list[tuple[float, float]], z_min: float, z_max: float) -> mf.Manifold:
    """Transforma uma lista de pontos 2D (polígono) em um bloco 3D extrudado de z_min até z_max."""
    poly = Polygon(pontos_xy)
    if not poly.is_valid:
        poly = poly.buffer(0)
    if not poly.exterior.is_ccw:
        coords = list(poly.exterior.coords)[::-1][:-1]
    else:
        coords = list(poly.exterior.coords)[:-1]

    altura = z_max - z_min
    cs = mf.CrossSection([coords])
    return mf.Manifold.extrude(cs, altura).translate([0.0, 0.0, z_min])


# Explicação simples da função acima:
# Pega um desenho plano 2D (como o trapézio do encaixe) e dá altura 3D para ele.


def dividir_solido_em_eixo(
    solido: mf.Manifold,
    eixo: str,
    cortes: list[float],
    folga_mm: float = 0.20,
    usar_dovetail: bool = True,
) -> list[mf.Manifold]:
    """
    Corta um sólido 3D ao longo do eixo 'x' ou 'y' nas posições indicadas em 'cortes',
    adicionando encaixes rabo-de-andorinha (macho + fêmea com folga) em cada emenda.
    """
    if not cortes:
        return [solido]

    bbox = solido.bounding_box()  # (min_x, min_y, min_z, max_x, max_y, max_z)
    min_x, min_y, min_z, max_x, max_y, max_z = bbox
    margem = 10.0

    # Define os intervalos de corte do início ao fim da peça
    if eixo == "x":
        limites = [min_x - margem] + sorted(cortes) + [max_x + margem]
    else:
        limites = [min_y - margem] + sorted(cortes) + [max_y + margem]

    partes: list[mf.Manifold] = []
    for idx in range(len(limites) - 1):
        a = limites[idx]
        b = limites[idx + 1]

        # Caixa de recorte básica para esta fatia
        if eixo == "x":
            caixa = mf.Manifold.cube(
                [b - a, (max_y - min_y) + 2 * margem, (max_z - min_z) + 2 * margem],
                center=False,
            ).translate([a, min_y - margem, min_z - margem])
        else:
            caixa = mf.Manifold.cube(
                [(max_x - min_x) + 2 * margem, b - a, (max_z - min_z) + 2 * margem],
                center=False,
            ).translate([min_x - margem, a, min_z - margem])

        pedaco = solido ^ caixa  # Interseção booleana exata

        # Adiciona dentes macho na fronteira superior (b) e cava fêmea na fronteira inferior (a)
        if usar_dovetail:
            # Calcula posições de 1 ou 2 encaixes ao longo da altura/largura transversal
            if eixo == "x":
                extensao_transv = max_y - min_y
                if extensao_transv >= 55.0:
                    centros_transv = [min_y + extensao_transv * 0.28, min_y + extensao_transv * 0.72]
                else:
                    centros_transv = [(min_y + max_y) / 2.0]
            else:
                extensao_transv = max_x - min_x
                if extensao_transv >= 55.0:
                    centros_transv = [min_x + extensao_transv * 0.28, min_x + extensao_transv * 0.72]
                else:
                    centros_transv = [(min_x + max_x) / 2.0]

            # Se há uma próxima parte (corte em 'b'), adiciona o dente MACHO recortado do sólido original
            if idx < len(limites) - 2:
                for ct in centros_transv:
                    cx, cy = (b, ct) if eixo == "x" else (ct, b)
                    poly_macho = criar_poligono_dovetail(cx, cy, eixo, folga=0.0)
                    dente_macho = extrudar_poligono_2d(poly_macho, min_z - 1.0, max_z + 1.0)
                    # Intersecta com o sólido original para o dente só existir onde realmente há material!
                    dente_real = solido ^ dente_macho
                    if not dente_real.is_empty():
                        pedaco = pedaco + dente_real

            # Se há uma parte anterior (corte em 'a'), cava o rasgo FÊMEA com folga calibrada
            if idx > 0:
                for ct in centros_transv:
                    cx, cy = (a, ct) if eixo == "x" else (ct, a)
                    poly_femea = criar_poligono_dovetail(cx, cy, eixo, folga=folga_mm)
                    dente_femea = extrudar_poligono_2d(poly_femea, min_z - 1.0, max_z + 1.0)
                    pedaco = pedaco - dente_femea

        if not pedaco.is_empty():
            partes.append(pedaco)

    return partes


# Explicação simples da função acima:
# Pega uma peça grande (fachada, anel ou base), fatia nos pontos escolhidos e
# automaticamente cria os dentes macho de um lado e os encaixes fêmea com folga
# de 0,20 mm do outro — só onde realmente existe parede/material!


def dividir_solido_para_mesa_a1(
    solido: mf.Manifold,
    limite_mm: float = 228.0,
    folga_mm: float = 0.20,
    zonas_proibidas_x: list[tuple[float, float]] | None = None,
    zonas_proibidas_y: list[tuple[float, float]] | None = None,
    usar_dovetail: bool = True,
) -> list[mf.Manifold]:
    """
    Garante que qualquer sólido caiba na área útil da Bambu Lab A1 (<= 240 x 240 mm),
    cortando primeiro em X (se necessário) e depois em Y (se necessário), sempre
    desviando das janelas tanto na horizontal quanto na vertical.
    """
    bbox = solido.bounding_box()
    min_x, min_y, _, max_x, max_y, _ = bbox
    larg_x = max_x - min_x
    prof_y = max_y - min_y

    # 1. Corta no eixo X se ultrapassar o limite
    if larg_x > limite_mm:
        zonas_rel_x = [(z0 - min_x, z1 - min_x) for z0, z1 in (zonas_proibidas_x or [])]
        cortes_x_rel = escolher_cortes_inteligentes(larg_x, limite_mm, zonas_rel_x)
        cortes_x_abs = [min_x + c for c in cortes_x_rel]
        partes_x = dividir_solido_em_eixo(solido, "x", cortes_x_abs, folga_mm, usar_dovetail)
    else:
        partes_x = [solido]

    # 2. Para cada fatia de X, verifica se também precisa cortar em Y (ex: prédio de 80 cm de altura)
    resultado_final: list[mf.Manifold] = []
    for parte in partes_x:
        b = parte.bounding_box()
        p_y = b[4] - b[1]
        if p_y > limite_mm:
            zonas_rel_y = [(z0 - b[1], z1 - b[1]) for z0, z1 in (zonas_proibidas_y or [])]
            cortes_y_rel = escolher_cortes_inteligentes(p_y, limite_mm, zonas_rel_y)
            cortes_y_abs = [b[1] + c for c in cortes_y_rel]
            partes_y = dividir_solido_em_eixo(parte, "y", cortes_y_abs, folga_mm, usar_dovetail)
            resultado_final.extend(partes_y)
        else:
            resultado_final.append(parte)

    return resultado_final


# Explicação simples da função acima:
# É a função "corta-tudo" segura: você entrega qualquer peça da maquete e ela
# garante que todos os pedaços devolvidos cabem com folga na Bambu Lab A1.


def gerar_texto_baixo_relevo(
    texto: str,
    pos_x: float,
    pos_y: float,
    z_inicio: float = -0.1,
    profundidade: float = 0.6,
    altura_letra: float = 5.0,
    espessura_traco: float = 0.9,
) -> mf.Manifold | None:
    """
    Constrói um sólido 3D em formato de texto simples (ex: 'V1-F01') para ser
    subtraído na face interna (verso) de cada peça como identificação de montagem.
    """
    largura_letra = altura_letra * 0.62
    espacamento = altura_letra * 0.28
    tracos: list[mf.Manifold] = []
    cursor_x = pos_x

    for ch in texto.upper():
        segmentos = GLIFOS_VETORIAIS.get(ch)
        if segmentos:
            for (x0, y0), (x1, y1) in segmentos:
                p0x = cursor_x + x0 * largura_letra
                p0y = pos_y + y0 * altura_letra
                p1x = cursor_x + x1 * largura_letra
                p1y = pos_y + y1 * altura_letra

                dx, dy = p1x - p0x, p1y - p0y
                comp = math.hypot(dx, dy)
                if comp < 1e-4:
                    continue
                ang = math.degrees(math.atan2(dy, dx))
                barra = mf.Manifold.cube(
                    [comp + espessura_traco * 0.5, espessura_traco, profundidade],
                    center=False,
                ).translate([-espessura_traco * 0.25, -espessura_traco / 2.0, 0.0])
                barra = barra.rotate([0.0, 0.0, ang]).translate([p0x, p0y, z_inicio])
                tracos.append(barra)
        cursor_x += largura_letra + espacamento

    if not tracos:
        return None

    return mf.Manifold.batch_boolean(tracos, mf.OpType.Add)


# Explicação simples da função acima:
# Desenha letras e números em 3D (como "V1-F01") para carimbar em baixo-relevo
# no lado de trás de cada parede, assim você sabe exatamente qual peça é qual na mão!
