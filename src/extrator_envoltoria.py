"""
================================================================================
ARQUIVO: src/extrator_envoltoria.py
PARA QUE SERVE:
    Este arquivo é o "filtro inteligente" do projeto. Um arquivo IFC de um
    prédio real vem lotado de coisas que NÃO queremos imprimir na maquete
    (milhares de paredes internas, banheiros, portas internas, cercas/gradis
    de terreno e móveis).

    O que este módulo faz automaticamente:
    1) Lê as paredes, aberturas (janelas/portas), lajes e telhados do IFC,
       ignorando cercas, gradis e portões de terreno.
    2) Descobre a área real do edifício principal (descartando objetos soltos
       perdidos no terreno).
    3) Divide o prédio automaticamente em seus grandes volumes/andares reais
       (por exemplo: Térreo, 2º Pavimento, Torre de 8 andares, etc.).
    4) Em cada pavimento, "desenha uma linha por fora do prédio" (contorno
       externo real em 2D) para separar com precisão o que é FACHADA EXTERNA
       do que é parede interna — mesmo quando o Revit marcou errado!
    5) Transforma cada lado da fachada externa em uma ficha limpa contendo
       comprimento, altura e a posição exata de cada janela/porta vazada.
    6) Salva uma imagem de conferência mostrando em azul o que foi mantido
       (casca externa) e em cinza claro tudo o que foi descartado (interior).
================================================================================
"""

from __future__ import annotations

import json
import math
import os
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element as ifc_elem
import numpy as np
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches

from src.config import PASTA_SAIDA


# Palavras-chave típicas de cercas, gradis e itens auxiliares que ficam fora do edifício
PALAVRAS_IGNORAR = (
    "GRADIL",
    "CERCA",
    "PORTÃO",
    "PORTAO",
    "NÃO APARECE",
    "NAO APARECE",
    "MURO DE DIVISA",
    "CALÇADA",
    "CALCADA",
)


@dataclass
class AberturaFachada:
    """Representa uma janela ou porta vazada localizada em uma chapa de fachada."""

    tipo: str              # 'janela', 'porta' ou 'abertura'
    u_inicio_m: float      # Distância horizontal a partir do início da chapa (em metros)
    u_fim_m: float         # Distância horizontal até o fim da abertura (em metros)
    v_base_m: float        # Altura do peitoril/base a partir da base da chapa (em metros)
    v_topo_m: float        # Altura do topo da abertura a partir da base da chapa (em metros)
    nome_ifc: str = ""

    @property
    def largura_m(self) -> float:
        return max(0.0, self.u_fim_m - self.u_inicio_m)

    @property
    def altura_m(self) -> float:
        return max(0.0, self.v_topo_m - self.v_base_m)


# Explicação simples da classe acima:
# Guarda a posição exata de cada janela ou porta dentro de uma parede externa:
# onde ela começa na horizontal, onde termina, e a altura da base e do topo.


@dataclass
class SegmentoFachada:
    """Representa um lado plano da casca externa de um pavimento (virará 1 ou mais chapas)."""

    codigo: str                     # Ex: 'V1-F01' (Volume 1, Fachada 01)
    indice_volume: int              # Número do volume/pavimento (1 = Térreo, 2 = 2º Pav., etc.)
    ponto_inicio_xy: tuple[float, float]
    ponto_fim_xy: tuple[float, float]
    z_base_m: float
    z_topo_m: float
    comprimento_m: float
    altura_m: float
    angulo_graus: float
    normal_externa_xy: tuple[float, float]
    aberturas: list[AberturaFachada] = field(default_factory=list)


# Explicação simples da classe acima:
# Cada parede reta que fica do lado de fora do prédio vira um 'SegmentoFachada'.
# Ele sabe seu tamanho, sua direção (para onde aponta o lado de fora) e quais janelas tem.


@dataclass
class VolumePavimento:
    """Representa um grande bloco/pavimento do prédio com seu contorno externo e fachadas."""

    indice: int
    nome: str
    z_base_m: float
    z_topo_m: float
    poligono_externo_xy: list[tuple[float, float]]   # Lista de vértices (x, y) em metros
    area_m2: float
    perimetro_m: float
    fachadas: list[SegmentoFachada] = field(default_factory=list)


# Explicação simples da classe acima:
# Um prédio pode ter um térreo grande e um 2º andar menor (ou 8 andares iguais).
# Cada bloco com contorno próprio vira um 'VolumePavimento' com todas as suas fachadas.


@dataclass
class EnvoltoriaExtraida:
    """Resultado completo da extração da casca externa pronto para a Fase 4 (engenharia 3D)."""

    arquivo_origem: str
    origem_xy_m: tuple[float, float]     # Ponto mínimo (x, y) usado para zerar coordenadas
    z_solo_m: float                      # Cota de base do edifício (zerada na maquete)
    largura_x_m: float
    profundidade_y_m: float
    altura_z_m: float
    total_paredes_lidas: int
    paredes_externas_aproveitadas: int
    paredes_internas_descartadas: int
    total_aberturas_externas: int
    volumes: list[VolumePavimento] = field(default_factory=list)


# Explicação simples da classe acima:
# É a "pasta final" que este módulo entrega para o próximo módulo do sistema:
# contém apenas a casca externa limpa, com medidas zeradas e sem nada do interior.


def deve_ignorar_elemento(elemento) -> bool:
    """Verifica pelo nome/tipo se o elemento é cerca, gradil ou item fora do edifício."""
    texto = f"{elemento.Name or ''} {getattr(elemento, 'ObjectType', '') or ''}".upper()
    return any(palavra in texto for palavra in PALAVRAS_IGNORAR)


# Explicação simples da função acima:
# Olha o nome da peça no IFC (por exemplo "GRADIL UPA") e responde Sim/Não
# se ela deve ser ignorada por ser cerca ou item de terreno.


def extrair_caixas_elementos(modelo, elementos: list) -> list[dict]:
    """
    Converte uma lista de elementos IFC em caixas 3D (x_min..x_max, y_min..y_max, z_min..z_max)
    e polígonos 2D vistos de cima, usando múltiplos núcleos do processador para ser bem rápido.
    """
    if not elementos:
        return []

    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)

    num_threads = max(1, min(8, os.cpu_count() or 4))
    iterador = ifcopenshell.geom.iterator(settings, modelo, num_threads, include=elementos)

    resultados = []
    if iterador.initialize():
        while True:
            try:
                shape = iterador.get()
                verts = np.asarray(shape.geometry.verts, dtype=np.float64).reshape(-1, 3)
                if len(verts) >= 3:
                    el = modelo.by_id(shape.id)
                    vmin = verts.min(axis=0)
                    vmax = verts.max(axis=0)
                    # Polígono 2D em planta usando o envoltório convexo rápido da projeção XY
                    poly_2d = MultiPolygon([]).convex_hull
                    pts_xy = verts[:, :2]
                    # Usa caixa orientada mínima para paredes (super fiel mesmo em paredes inclinadas)
                    if len(pts_xy) >= 3:
                        from shapely.geometry import MultiPoint
                        poly_2d = MultiPoint(pts_xy).convex_hull
                        if not poly_2d.is_valid or poly_2d.area < 1e-4:
                            poly_2d = box(vmin[0], vmin[1], vmax[0], vmax[1])
                    else:
                        poly_2d = box(vmin[0], vmin[1], vmax[0], vmax[1])

                    resultados.append(
                        {
                            "id": shape.id,
                            "elemento": el,
                            "tipo": el.is_a(),
                            "nome": el.ObjectType or el.Name or el.is_a(),
                            "vmin": vmin,
                            "vmax": vmax,
                            "poly_2d": poly_2d,
                        }
                    )
            except Exception:
                pass

            if not iterador.next():
                break

    return resultados


# Explicação simples da função acima:
# Pega as paredes, janelas e lajes do IFC e mede a posição exata de cada uma
# em 3D (usando vários núcleos do computador ao mesmo tempo para rodar rapidinho).


def identificar_faixas_de_volumes(caixas_paredes: list[dict], z_solo_m: float, z_topo_m: float) -> list[tuple[str, float, float]]:
    """
    Descobre automaticamente os grandes pavimentos/volumes verticais do prédio
    analisando onde existem mudanças bruscas de área em planta (recuos) ou grandes lajes.

    Exemplo: no Madalosso, o térreo vai de ~1,2 m a ~6,6 m (área grande) e o
    2º pavimento vai de ~6,6 m a ~11,2 m (área menor, recuada).
    """
    altura_total = z_topo_m - z_solo_m
    if altura_total <= 0.5:
        return [("Volume Único", z_solo_m, z_topo_m)]

    # Fatia o prédio de 0,5 m em 0,5 m e mede a área aproximada ocupada pelas paredes em cada altura
    passo_z = 0.5
    cotas = np.arange(z_solo_m + 0.3, z_topo_m - 0.1, passo_z)
    areas_por_cota = []

    for z in cotas:
        polys = [c["poly_2d"].buffer(0.3) for c in caixas_paredes if c["vmin"][2] <= z <= c["vmax"][2]]
        if not polys:
            areas_por_cota.append((float(z), 0.0, None))
            continue
        uniao = unary_union(polys)
        # Fecha o interior para medir a área de planta real do pavimento (sem muros finos de divisa)
        if isinstance(uniao, Polygon):
            casca = remover_muros_soltos_de_divisa(Polygon(uniao.exterior))
        elif isinstance(uniao, MultiPolygon):
            casca_bruta = max((Polygon(p.exterior) for p in uniao.geoms), key=lambda g: g.area)
            casca = remover_muros_soltos_de_divisa(casca_bruta)
        else:
            casca = uniao
        areas_por_cota.append((float(z), float(casca.area), casca))

    # Filtra cotas vazias ou insignificantes (ex: pontas de chaminé ou antenas < 3% da área máxima)
    area_max = max((a[1] for a in areas_por_cota), default=0.0)
    if area_max <= 1.0:
        return [("Volume Único", z_solo_m, z_topo_m)]

    cotas_validas = [a for a in areas_por_cota if a[1] >= area_max * 0.06]
    if not cotas_validas:
        return [("Volume Único", z_solo_m, z_topo_m)]

    # Agrupa cotas vizinhas cuja área de planta é parecida (diferença < 22%)
    # Quando a área muda muito (ex: termina o térreo grande e começa o 2º andar menor), cria um novo volume!
    grupos: list[list[tuple]] = [[cotas_validas[0]]]
    for item in cotas_validas[1:]:
        area_ref = np.median([x[1] for x in grupos[-1]])
        dif_rel = abs(item[1] - area_ref) / max(area_ref, 1.0)
        if dif_rel > 0.22:
            grupos.append([item])
        else:
            grupos[-1].append(item)

    # Junta grupos muito finos (< 1,2 m de altura, como platibandas finas ou transição de laje) ao vizinho
    grupos_filtrados = []
    for g in grupos:
        alt_g = (g[-1][0] - g[0][0]) + passo_z
        if alt_g < 1.2 and grupos_filtrados:
            grupos_filtrados[-1].extend(g)
        else:
            grupos_filtrados.append(g)

    # Converte grupos em intervalos contínuos (z_inicio, z_fim) sem buracos entre um volume e outro
    faixas: list[tuple[str, float, float]] = []
    for idx, g in enumerate(grupos_filtrados):
        z_ini = z_solo_m if not faixas else faixas[-1][2]
        z_fim = (g[-1][0] + passo_z / 2.0)
        if idx == len(grupos_filtrados) - 1:
            z_fim = min(z_topo_m, g[-1][0] + 1.0)
        nome = "Térreo" if not faixas else f"Pavimento Superior {len(faixas)}"
        if z_fim - z_ini >= 1.0:
            faixas.append((nome, round(z_ini, 3), round(z_fim, 3)))

    return faixas if faixas else [("Volume Único", round(z_solo_m, 3), round(z_topo_m, 3))]


# Explicação simples da função acima:
# Olha o prédio de baixo para cima de meio em meio metro. Onde a planta do prédio
# diminui (por exemplo, o térreo grande acaba e começa o 2º andar menor), ele
# detecta automaticamente que ali nasce um novo bloco/pavimento.


def remover_muros_soltos_de_divisa(poligono: Polygon, espessura_minima_corpo_m: float = 3.2) -> Polygon:
    """
    Elimina muros finos de divisa, cercas de alvenaria ou apêndices soltos que
    encostam no prédio mas não fazem parte do corpo fechado da edificação.
    Usa abertura morfológica (encolhe e expande de volta): tudo que for mais fino
    que 'espessura_minima_corpo_m' some automaticamente sem deformar o prédio!
    """
    raio = espessura_minima_corpo_m / 2.0
    encolhido = poligono.buffer(-raio, join_style=2)
    if encolhido.is_empty:
        return poligono
    if isinstance(encolhido, MultiPolygon):
        # Mantém o corpo principal e blocos anexos relevantes (>= 15% da área do maior)
        maior = max(g.area for g in encolhido.geoms)
        encolhido = unary_union([g for g in encolhido.geoms if g.area >= maior * 0.15])
    aberto = encolhido.buffer(raio, join_style=2)
    if isinstance(aberto, MultiPolygon):
        aberto = max(aberto.geoms, key=lambda g: g.area)
    return Polygon(aberto.exterior)


# Explicação simples da função acima:
# Muros de terreno encostados no prédio são fininhos (15 a 30 cm), enquanto o
# prédio de verdade tem metros de largura. Esta função "encolhe e estica de volta"
# o desenho: os muros fininhos desaparecem e o prédio fica limpo e intacto!


def simplificar_poligono_ortogonal(poligono: Polygon, tolerancia_simplificacao_m: float = 0.25) -> Polygon:
    """
    Limpa micro-degraus e dentes minúsculos do contorno externo do prédio preservando
    quinas arquitetônicas reais, para gerar chapas de fachada retas e fáceis de montar.
    """
    # 1. Remove muros de divisa soltos (apêndices finos sem ambiente interno)
    sem_muros = remover_muros_soltos_de_divisa(poligono, espessura_minima_corpo_m=3.2)

    # 2. Fecha pequenas frestas externas (ex: portas abertas ou recuos de pilar de 20 cm)
    suave = sem_muros.buffer(0.35, join_style=2).buffer(-0.35, join_style=2)
    if isinstance(suave, MultiPolygon):
        suave = max(suave.geoms, key=lambda p: p.area)

    limpo = Polygon(suave.exterior).simplify(tolerancia_simplificacao_m, preserve_topology=True)
    if isinstance(limpo, MultiPolygon):
        limpo = max(limpo.geoms, key=lambda p: p.area)

    # Garante orientação anti-horária (CCW) para que o vetor "à direita" aponte sempre para FORA do prédio
    if not limpo.exterior.is_ccw:
        limpo = Polygon(list(limpo.exterior.coords)[::-1])

    # Remove segmentos colineares muito curtos (< 0,60 m) fundindo vértices quase iguais
    coords = list(limpo.exterior.coords)[:-1]
    filtradas = []
    for pt in coords:
        if not filtradas:
            filtradas.append(pt)
        else:
            dist = math.hypot(pt[0] - filtradas[-1][0], pt[1] - filtradas[-1][1])
            if dist >= 0.60:
                filtradas.append(pt)
    if len(filtradas) >= 3:
        if math.hypot(filtradas[0][0] - filtradas[-1][0], filtradas[0][1] - filtradas[-1][1]) < 0.60:
            filtradas.pop()
    if len(filtradas) >= 3:
        candidato = Polygon(filtradas)
        if candidato.is_valid and candidato.area > 1.0:
            limpo = candidato

    return limpo


# Explicação simples da função acima:
# Alisa o contorno de fora do prédio tirando "dentes" minúsculos de poucos
# centímetros (que na maquete virariam defeito), deixando paredes bem retas e limpas.


def extrair_aberturas_no_segmento(
    p0: tuple[float, float],
    p1: tuple[float, float],
    z_base: float,
    z_topo: float,
    caixas_aberturas: list[dict],
    tolerancia_distancia_m: float = 0.65,
) -> list[AberturaFachada]:
    """
    Projeta todas as janelas e portas reais do IFC que encostam neste segmento de
    fachada (dentro de 65 cm da linha externa e na faixa de altura do volume),
    removendo sobreposições duplicadas.
    """
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    comp = math.hypot(dx, dy)
    if comp < 0.2:
        return []

    ux, uy = dx / comp, dy / comp
    linha = LineString([p0, p1])

    aberturas: list[AberturaFachada] = []
    for ab in caixas_aberturas:
        # Verifica se a abertura está na faixa vertical deste volume
        z0 = max(float(ab["vmin"][2]), z_base)
        z1 = min(float(ab["vmax"][2]), z_topo)
        if (z1 - z0) < 0.35:
            continue

        # Verifica distância horizontal até a fachada
        dist = linha.distance(ab["poly_2d"])
        if dist > tolerancia_distancia_m:
            continue

        # Projeta os 4 cantos da caixa XY sobre o eixo U da fachada
        xs = [ab["vmin"][0], ab["vmax"][0]]
        ys = [ab["vmin"][1], ab["vmax"][1]]
        proj_u = [((x - p0[0]) * ux + (y - p0[1]) * uy) for x in xs for y in ys]
        u0 = max(0.05, min(proj_u))
        u1 = min(comp - 0.05, max(proj_u))
        if (u1 - u0) < 0.30:
            continue

        tipo_ifc = ab["tipo"]
        if tipo_ifc == "IfcWindow":
            tipo = "janela"
        elif tipo_ifc == "IfcDoor":
            tipo = "porta"
        else:
            tipo = "abertura"

        aberturas.append(
            AberturaFachada(
                tipo=tipo,
                u_inicio_m=round(u0, 3),
                u_fim_m=round(u1, 3),
                v_base_m=round(z0 - z_base, 3),
                v_topo_m=round(z1 - z_base, 3),
                nome_ifc=ab["nome"],
            )
        )

    # Remove janelas/portas quase idênticas ou sobrepostas (mantém a maior)
    aberturas.sort(key=lambda a: (a.u_inicio_m, -(a.largura_m * a.altura_m)))
    limpas: list[AberturaFachada] = []
    for cand in aberturas:
        duplicada = False
        for ex in limpas:
            inter_u = min(cand.u_fim_m, ex.u_fim_m) - max(cand.u_inicio_m, ex.u_inicio_m)
            inter_v = min(cand.v_topo_m, ex.v_topo_m) - max(cand.v_base_m, ex.v_base_m)
            if inter_u > 0.15 and inter_v > 0.15:
                duplicada = True
                break
        if not duplicada:
            limpas.append(cand)

    return limpas


# Explicação simples da função acima:
# Pega cada janela e porta do IFC que fica encostada naquela parede externa e
# calcula exatamente em qual posição (esquerda-direita e altura) ela deve ser vazada.


def salvar_preview_envoltoria(
    envoltoria: EnvoltoriaExtraida,
    caixas_paredes: list[dict],
    paredes_externas_ids: set[int],
    caminho_png: Path,
) -> None:
    """
    Gera uma imagem comparativa Antes vs. Depois em planta baixa:
    - Esquerda: todas as paredes do IFC (cinza = descartadas do interior, azul = mantidas).
    - Direita: casca externa limpa dividida em volumes e chapas numeradas (prontas p/ impressão).
    """
    ox, oy = envoltoria.origem_xy_m
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 7), dpi=150)

    # Painel 1: Antes (tudo que veio no IFC)
    ax1.set_facecolor("#f8fafc")
    for c in caixas_paredes:
        p = c["poly_2d"]
        if isinstance(p, Polygon):
            xs, ys = p.exterior.xy
            xs = [x - ox for x in xs]
            ys = [y - oy for y in ys]
            if c["id"] in paredes_externas_ids:
                ax1.fill(xs, ys, facecolor="#2563eb", edgecolor="#1d4ed8", alpha=0.85, linewidth=0.8)
            else:
                ax1.fill(xs, ys, facecolor="#cbd5e1", edgecolor="#94a3b8", alpha=0.45, linewidth=0.4)

    ax1.set_title(
        f"ANTES — Filtro da Casca Externa\n"
        f"Azul: {envoltoria.paredes_externas_aproveitadas} paredes externas | "
        f"Cinza: {envoltoria.paredes_internas_descartadas} internas descartadas",
        fontsize=10.5,
        fontweight="bold",
    )
    ax1.set_xlabel("X (m)")
    ax1.set_ylabel("Y (m)")
    ax1.set_aspect("equal", adjustable="datalim")
    ax1.grid(True, linestyle=":", alpha=0.5)

    # Painel 2: Depois (volumes limpos e chapas numeradas)
    ax2.set_facecolor("#f8fafc")
    cores_vol = ["#1d4ed8", "#dc2626", "#059669", "#7c3aed"]
    for vol in envoltoria.volumes:
        cor = cores_vol[(vol.indice - 1) % len(cores_vol)]
        pts = vol.poligono_externo_xy
        xs = [p[0] for p in pts] + [pts[0][0]]
        ys = [p[1] for p in pts] + [pts[0][1]]
        ax2.fill(xs, ys, facecolor=cor, alpha=0.10)
        ax2.plot(xs, ys, color=cor, linewidth=2.2, label=f"Vol {vol.indice}: {vol.nome} ({vol.z_base_m:.1f}–{vol.z_topo_m:.1f} m)")

        for f in vol.fachadas:
            mx = (f.ponto_inicio_xy[0] + f.ponto_fim_xy[0]) / 2.0 + f.normal_externa_xy[0] * 1.4
            my = (f.ponto_inicio_xy[1] + f.ponto_fim_xy[1]) / 2.0 + f.normal_externa_xy[1] * 1.4
            if f.comprimento_m >= 3.0:
                rotulo = f"{f.codigo}\n({len(f.aberturas)} ab.)" if f.aberturas else f.codigo
                ax2.text(mx, my, rotulo, fontsize=7, ha="center", va="center", color=cor, fontweight="bold")

            # Marca as janelas externas em laranja sobre a linha da fachada
            dx = f.ponto_fim_xy[0] - f.ponto_inicio_xy[0]
            dy = f.ponto_fim_xy[1] - f.ponto_inicio_xy[1]
            ux, uy = dx / f.comprimento_m, dy / f.comprimento_m
            for ab in f.aberturas:
                x0 = f.ponto_inicio_xy[0] + ux * ab.u_inicio_m
                y0 = f.ponto_inicio_xy[1] + uy * ab.u_inicio_m
                x1 = f.ponto_inicio_xy[0] + ux * ab.u_fim_m
                y1 = f.ponto_inicio_xy[1] + uy * ab.u_fim_m
                ax2.plot([x0, x1], [y0, y1], color="#f59e0b", linewidth=3.5, solid_capstyle="butt")

    ax2.set_title(
        f"DEPOIS — Casca Externa Limpa (Sistema Híbrido)\n"
        f"{len(envoltoria.volumes)} volumes | "
        f"{sum(len(v.fachadas) for v in envoltoria.volumes)} chapas | "
        f"{envoltoria.total_aberturas_externas} janelas/portas externas (laranja)",
        fontsize=10.5,
        fontweight="bold",
    )
    ax2.set_xlabel("X (m)")
    ax2.set_ylabel("Y (m)")
    ax2.set_aspect("equal", adjustable="datalim")
    ax2.legend(loc="best", fontsize=8)
    ax2.grid(True, linestyle=":", alpha=0.5)

    plt.tight_layout()
    plt.savefig(caminho_png)
    plt.close(fig)


# Explicação simples da função acima:
# Cria uma figura lado a lado para você ver com os próprios olhos toda a limpeza
# que o sistema fez: à esquerda o prédio cheio de paredes internas em cinza, e à
# direita só a casca externa limpa, numerada e com as janelas em laranja.


def extrair_envoltoria_ifc(caminho_ifc: Path, pasta_saida: Path | None = None) -> tuple[EnvoltoriaExtraida, Path]:
    """
    Pipeline principal da Fase 3: lê o IFC, remove cercas e objetos soltos, isola
    a casca externa por pavimento, identifica todas as janelas/portas externas e
    salva um resumo em JSON + imagem PNG comparativa.
    """
    caminho_ifc = Path(caminho_ifc)
    if pasta_saida is None:
        pasta_saida = PASTA_SAIDA / caminho_ifc.stem
    pasta_saida.mkdir(parents=True, exist_ok=True)

    modelo = ifcopenshell.open(str(caminho_ifc))

    # 1. Coleta paredes, janelas e portas filtrando cercas/gradis de terreno
    paredes_ifc = [w for w in modelo.by_type("IfcWall") if not deve_ignorar_elemento(w)]
    janelas_ifc = [w for w in modelo.by_type("IfcWindow") if not deve_ignorar_elemento(w)]
    portas_ifc = [d for d in modelo.by_type("IfcDoor") if not deve_ignorar_elemento(d)]

    caixas_paredes_brutas = extrair_caixas_elementos(modelo, paredes_ifc)
    caixas_aberturas = extrair_caixas_elementos(modelo, janelas_ifc + portas_ifc)

    if not caixas_paredes_brutas:
        raise RuntimeError("Nenhuma parede válida foi encontrada neste arquivo IFC.")

    # 2. Isola o corpo principal do edifício (descarta pequenas guaritas/muros isolados longe do prédio)
    uniao_geral = unary_union([c["poly_2d"].buffer(1.2) for c in caixas_paredes_brutas])
    if isinstance(uniao_geral, MultiPolygon):
        # Mantém o maior aglomerado (o prédio principal) e blocos com pelo menos 15% da área dele
        maior_area = max(g.area for g in uniao_geral.geoms)
        bloco_principal = unary_union([g for g in uniao_geral.geoms if g.area >= maior_area * 0.15])
    else:
        bloco_principal = uniao_geral

    caixas_paredes = [c for c in caixas_paredes_brutas if bloco_principal.intersects(c["poly_2d"])]
    caixas_aberturas = [a for a in caixas_aberturas if bloco_principal.buffer(1.0).intersects(a["poly_2d"])]

    # Mede o envelope real do prédio principal (sem cercas e sem muros perdidos)
    z_bases = np.array([c["vmin"][2] for c in caixas_paredes])
    z_topos = np.array([c["vmax"][2] for c in caixas_paredes])
    # Usa percentil 2% como solo para não puxar o prédio inteiro para baixo por causa de um poço de elevador
    z_solo = float(np.percentile(z_bases, 2))
    z_topo = float(np.percentile(z_topos, 99.5))

    min_x = float(min(c["vmin"][0] for c in caixas_paredes))
    min_y = float(min(c["vmin"][1] for c in caixas_paredes))
    max_x = float(max(c["vmax"][0] for c in caixas_paredes))
    max_y = float(max(c["vmax"][1] for c in caixas_paredes))

    # 3. Identifica os grandes volumes verticais do prédio (ex: Térreo grande + 2º Andar menor)
    faixas = identificar_faixas_de_volumes(caixas_paredes, z_solo, z_topo)

    volumes: list[VolumePavimento] = []
    paredes_externas_ids: set[int] = set()
    total_aberturas_externas = 0

    for idx_vol, (nome_vol, z_ini, z_fim) in enumerate(faixas, start=1):
        # Paredes que realmente cruzam a metade central deste volume
        z_meio_ini = z_ini + 0.4
        z_meio_fim = z_fim - 0.4
        paredes_vol = [
            c for c in caixas_paredes
            if c["vmax"][2] >= z_meio_ini and c["vmin"][2] <= z_meio_fim
        ]
        if not paredes_vol:
            continue

        # Constrói o contorno externo contínuo deste pavimento fechando vãos de portas/janelas
        uniao_vol = unary_union([c["poly_2d"].buffer(0.85, join_style=2) for c in paredes_vol])
        if isinstance(uniao_vol, MultiPolygon):
            uniao_vol = max(uniao_vol.geoms, key=lambda g: g.area)
        contorno_bruto = Polygon(uniao_vol.exterior).buffer(-0.85, join_style=2)
        if isinstance(contorno_bruto, MultiPolygon):
            contorno_bruto = max(contorno_bruto.geoms, key=lambda g: g.area)

        contorno_limpo = simplificar_poligono_ortogonal(contorno_bruto, tolerancia_simplificacao_m=0.35)
        borda_externa = contorno_limpo.exterior

        # Marca quais paredes reais do IFC pertencem à casca externa (distância <= 0,65 m da borda)
        for c in paredes_vol:
            if borda_externa.distance(c["poly_2d"]) <= 0.65:
                paredes_externas_ids.add(c["id"])

        # Converte cada aresta do polígono limpo em um SegmentoFachada (com coordenadas zeradas em min_x, min_y)
        coords = list(contorno_limpo.exterior.coords)
        fachadas: list[SegmentoFachada] = []

        for i in range(len(coords) - 1):
            p0_abs = (float(coords[i][0]), float(coords[i][1]))
            p1_abs = (float(coords[i + 1][0]), float(coords[i + 1][1]))
            comp = math.hypot(p1_abs[0] - p0_abs[0], p1_abs[1] - p0_abs[1])
            if comp < 0.30:
                continue

            dx = (p1_abs[0] - p0_abs[0]) / comp
            dy = (p1_abs[1] - p0_abs[1]) / comp
            # Em polígono anti-horário (CCW), a normal externa (para fora) é (dy, -dx)
            normal_ext = (round(dy, 4), round(-dx, 4))
            angulo = round(math.degrees(math.atan2(dy, dx)), 2)

            aberturas = extrair_aberturas_no_segmento(
                p0_abs, p1_abs, z_ini, z_fim, caixas_aberturas
            )
            total_aberturas_externas += len(aberturas)

            p0_rel = (round(p0_abs[0] - min_x, 3), round(p0_abs[1] - min_y, 3))
            p1_rel = (round(p1_abs[0] - min_x, 3), round(p1_abs[1] - min_y, 3))

            fachadas.append(
                SegmentoFachada(
                    codigo=f"V{idx_vol}-F{len(fachadas) + 1:02d}",
                    indice_volume=idx_vol,
                    ponto_inicio_xy=p0_rel,
                    ponto_fim_xy=p1_rel,
                    z_base_m=round(z_ini - z_solo, 3),
                    z_topo_m=round(z_fim - z_solo, 3),
                    comprimento_m=round(comp, 3),
                    altura_m=round(z_fim - z_ini, 3),
                    angulo_graus=angulo,
                    normal_externa_xy=normal_ext,
                    aberturas=aberturas,
                )
            )

        coords_rel = [(round(float(x) - min_x, 3), round(float(y) - min_y, 3)) for x, y in coords[:-1]]
        volumes.append(
            VolumePavimento(
                indice=idx_vol,
                nome=nome_vol,
                z_base_m=round(z_ini - z_solo, 3),
                z_topo_m=round(z_fim - z_solo, 3),
                poligono_externo_xy=coords_rel,
                area_m2=round(float(contorno_limpo.area), 2),
                perimetro_m=round(float(contorno_limpo.length), 2),
                fachadas=fachadas,
            )
        )

    # Recalcula a caixa envolvente final a partir dos volumes limpos (sem muros de divisa!)
    if volumes:
        todos_pts_rel = [pt for v in volumes for pt in v.poligono_externo_xy]
        dx_shift = min(p[0] for p in todos_pts_rel)
        dy_shift = min(p[1] for p in todos_pts_rel)
        min_x_final = min_x + dx_shift
        min_y_final = min_y + dy_shift
        for v in volumes:
            v.poligono_externo_xy = [(round(x - dx_shift, 3), round(y - dy_shift, 3)) for x, y in v.poligono_externo_xy]
            for f in v.fachadas:
                f.ponto_inicio_xy = (round(f.ponto_inicio_xy[0] - dx_shift, 3), round(f.ponto_inicio_xy[1] - dy_shift, 3))
                f.ponto_fim_xy = (round(f.ponto_fim_xy[0] - dx_shift, 3), round(f.ponto_fim_xy[1] - dy_shift, 3))
        todos_pts_zerados = [pt for v in volumes for pt in v.poligono_externo_xy]
        larg_final = max(p[0] for p in todos_pts_zerados)
        prof_final = max(p[1] for p in todos_pts_zerados)
        alt_final = max(v.z_topo_m for v in volumes)
    else:
        min_x_final, min_y_final = min_x, min_y
        larg_final, prof_final, alt_final = max_x - min_x, max_y - min_y, z_topo - z_solo

    envoltoria = EnvoltoriaExtraida(
        arquivo_origem=caminho_ifc.name,
        origem_xy_m=(round(min_x_final, 3), round(min_y_final, 3)),
        z_solo_m=round(z_solo, 3),
        largura_x_m=round(larg_final, 3),
        profundidade_y_m=round(prof_final, 3),
        altura_z_m=round(alt_final, 3),
        total_paredes_lidas=len(caixas_paredes_brutas),
        paredes_externas_aproveitadas=len(paredes_externas_ids),
        paredes_internas_descartadas=len(caixas_paredes_brutas) - len(paredes_externas_ids),
        total_aberturas_externas=total_aberturas_externas,
        volumes=volumes,
    )

    # Salva JSON da envoltória e imagem comparativa Antes vs. Depois
    caminho_json = pasta_saida / "envoltoria_extraida.json"
    caminho_json.write_text(json.dumps(asdict(envoltoria), indent=2, ensure_ascii=False), encoding="utf-8")

    caminho_preview = pasta_saida / "preview_envoltoria.png"
    salvar_preview_envoltoria(envoltoria, caixas_paredes, paredes_externas_ids, caminho_preview)

    return envoltoria, caminho_preview


# Explicação simples da função acima:
# É a função principal que você chama passando o arquivo IFC. Ela limpa tudo,
# separa só a casca externa de cada pavimento, encontra as janelas externas e
# salva tanto os dados em JSON quanto a imagem de Antes vs. Depois.


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python -m src.extrator_envoltoria <caminho_do_arquivo.ifc> [pasta_saida]")
        sys.exit(1)

    ifc_p = Path(sys.argv[1])
    out_p = Path(sys.argv[2]) if len(sys.argv) >= 3 else None
    env, prev = extrair_envoltoria_ifc(ifc_p, out_p)
    print(f"=== ENVOLTÓRIA EXTRAÍDA COM SUCESSO ===")
    print(f"Dimensões do prédio principal: {env.largura_x_m} x {env.profundidade_y_m} x {env.altura_z_m} m")
    print(f"Paredes externas mantidas: {env.paredes_externas_aproveitadas} | Internas descartadas: {env.paredes_internas_descartadas}")
    print(f"Aberturas externas (janelas/portas): {env.total_aberturas_externas}")
    for v in env.volumes:
        print(f"  Vol {v.indice} ({v.nome}): z={v.z_base_m}..{v.z_topo_m}m | área={v.area_m2}m² | {len(v.fachadas)} chapas")
    print(f"Preview salvo em: {prev}")


# ==============================================================================
# EVOLUÇÃO v2.0 — EXTRAÇÃO DE GEOMETRIA 3D REAL EXTERNA DO IFC
# (Mantém 100% de fidelidade a marquises, degraus de platibanda, ACM,
#  claraboias, barrilete/caixa d'água e todas as aberturas reais do prédio!)
# ==============================================================================

# Camadas cosméticas finas ou itens de terreno que poluem a impressão 3D e devem ser ignorados na v2
PALAVRAS_COSMETICAS_OU_TERRENO = (
    "GRADIL",
    "CERCA",
    "PORTÃO",
    "PORTAO",
    "NÃO APARECE",
    "NAO APARECE",
    "PINTURA",
    "REBOCO",
    "CERÂMICA",
    "CERAMICA",
    "CHAPISCO",
    "MASSA",
    "GESSO",
    "FORRO",
    "CONTRAPISO",
    "GRAMA",
    "BRITA",
    "PLATAFORMA",
    "CALÇADA",
    "CALCADA",
    "STREET",
    "ROAD",
    "LANDING",
    "PATAMAR",
    "STRINGER",
    "STAIR",
)


@dataclass
class ElementoMalha3D:
    """Guarda a malha 3D real de um elemento externo extraído diretamente do IFC (em metros, zerado na origem)."""

    papel: str                  # 'parede_externa', 'marquise', 'cobertura', 'claraboia', 'esquadria'
    nome_ifc: str
    vertices_m: np.ndarray      # Array Nx3 em metros (já zerado em min_x, min_y, z_solo)
    faces: np.ndarray           # Array Mx3 de índices de triângulos
    vmin_m: tuple[float, float, float]
    vmax_m: tuple[float, float, float]


# Explicação simples da classe acima:
# Armazena o desenho 3D verdadeiro de uma peça do IFC (como uma marquise, uma
# parede externa com janela vazada, uma claraboia ou um telhado) já com as medidas zeradas.


@dataclass
class ModeloRealExtraido:
    """Conjunto completo da geometria 3D real do prédio pronta para a Engenharia v2/v3."""

    arquivo_origem: str
    origem_xyz_m: tuple[float, float, float]
    dimensoes_m: tuple[float, float, float]
    poligono_base_xy_m: list[tuple[float, float]]
    total_elementos_lidos: int
    paredes_externas_mantidas: int
    paredes_internas_descartadas: int
    elementos: list[ElementoMalha3D] = field(default_factory=list)
    niveis_pavimentos_m: list[tuple[str, float, float]] = field(default_factory=list)
    com_interior: bool = False


# Explicação simples da classe acima:
# É a "caixa completa" da v2 que reúne todas as peças reais do lado de fora do
# prédio (paredes, platibandas, marquises, claraboias, telhados e esquadrias)
# deixando todo o miolo interno de fora para economizar filamento e caber o LED.


def _eh_cosmetico_ou_terreno(elemento) -> bool:
    """Retorna True se o elemento for camada fina de pintura/reboco, piso de terreno ou cerca."""
    texto = f"{elemento.Name or ''} {getattr(elemento, 'ObjectType', '') or ''}".upper()
    return any(p in texto for p in PALAVRAS_COSMETICAS_OU_TERRENO)


# Explicação simples da função acima:
# Filtra fora "camadas de tinta", rebocos de 1 cm, grama, calçada e cercas para
# deixar só a estrutura real que importa na maquete 3D.


def _obter_parede_hospedeira_id(elemento) -> int | None:
    """
    Descobre no próprio IFC qual é o ID da parede (IfcWall) onde uma janela ou
    porta está instalada (via FillsVoids -> IfcOpeningElement -> VoidsElements).
    Isso garante precisão cirúrgica: só entram portas e janelas de paredes EXTERNAS!
    """
    try:
        for rel in getattr(elemento, "FillsVoids", None) or []:
            abertura = getattr(rel, "RelatingOpeningElement", None)
            if abertura is None:
                continue
            for vrel in getattr(abertura, "VoidsElements", None) or []:
                parede = getattr(vrel, "RelatingBuildingElement", None)
                if parede is not None:
                    return int(parede.id())
    except Exception:
        pass
    return None


# Explicação simples da função acima:
# Pergunta diretamente ao arquivo IFC: "em qual parede esta porta ou janela está
# encaixada?". Assim sabemos com 100% de certeza se ela fica na fachada externa
# ou num banheiro interno — sem chutes!


def _obter_mapa_curtain_wall(modelo) -> dict[int, int]:
    """
    Mapeia cada montante (IfcMember) e painel de vidro (IfcPlate) ao ID da sua
    fachada-cortina mãe (IfcCurtainWall), para nunca perder pedaços soltos de
    uma fachada de vidro externa!
    """
    mapa: dict[int, int] = {}
    for cw in modelo.by_type("IfcCurtainWall"):
        cw_id = int(cw.id())
        for rel in getattr(cw, "IsDecomposedBy", None) or []:
            for filho in getattr(rel, "RelatedObjects", None) or []:
                mapa[int(filho.id())] = cw_id
    return mapa


# Explicação simples da função acima:
# Liga cada barrinha de alumínio e cada vidro à sua "fachada-cortina" completa,
# garantindo que todas as barras de todos os andares (inclusive 3º andar recuado)
# sejam extraídas juntas sem faltar nenhuma!


def _separar_faces_opacas_e_vidro(
    verts: np.ndarray,
    faces: np.ndarray,
    materials,
    material_ids: np.ndarray,
) -> tuple[tuple[np.ndarray, np.ndarray] | None, tuple[np.ndarray, np.ndarray] | None]:
    """
    Usa os materiais verdadeiros do IFC (transparência de cada face) para separar
    uma janela ou porta real em duas malhas limpas:
      1) Parte OPACA (moldura, batente, quadradinhos/pinázios, folha de porta, maçaneta);
      2) Parte VIDRO (placas transparentes que viram acetato fosco p/ passar luz do LED).
    """
    if len(faces) == 0:
        return None, None

    if materials and len(material_ids) == len(faces):
        indices_vidro = {
            idx
            for idx, mt in enumerate(materials)
            if (getattr(mt, "transparency", 0.0) or 0.0) >= 0.35
            or any(k in (getattr(mt, "name", "") or "").upper() for k in ("GLASS", "VIDRO", "GLAZ"))
        }
        if indices_vidro:
            mask_vidro = np.isin(material_ids, list(indices_vidro))
            f_opaco = faces[~mask_vidro]
            f_vidro = faces[mask_vidro]
        else:
            f_opaco = faces
            f_vidro = np.empty((0, 3), dtype=np.int32)
    else:
        f_opaco = faces
        f_vidro = np.empty((0, 3), dtype=np.int32)

    def _compactar(f_sub: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
        if len(f_sub) < 2:
            return None
        uniq, inv = np.unique(f_sub, return_inverse=True)
        return verts[uniq].copy(), inv.reshape(-1, 3).astype(np.int32)

    return _compactar(f_opaco), _compactar(f_vidro)


# Explicação simples da função acima:
# Olha cada triângulo de uma janela ou porta do IFC e pergunta: "isso é madeira/metal
# da moldura e da porta, ou é vidro transparente?". A moldura e a porta vão para a
# impressora 3D em relevo real, e o vidro fica vazado para o acetato + LED brilhar!


def _calcular_contornos_por_pavimento(
    modelo,
    fechamentos_no_corpo: list[dict],
    z_solo: float,
    z_topo_max: float,
) -> list[tuple[float, float, Polygon]]:
    """
    Calcula o contorno externo REAL de CADA andar do edifício separadamente
    (usando os níveis reais de IfcBuildingStorey do IFC, com fallback automático
    de fatias de 3,5 m). Assim, andares superiores recuados (como um 3º andar
    menor que o 2º) têm seu próprio contorno externo exato e NÃO perdem suas
    esquadrias, fachadas-cortina nem portas de terraço!
    """
    cotas_brutas: list[float] = []
    for st in modelo.by_type("IfcBuildingStorey"):
        elev = getattr(st, "Elevation", None)
        if elev is None:
            continue
        val = float(elev)
        # Normaliza milímetros/centímetros para metros comparando com a altura real das paredes
        if abs(val) > max(abs(z_topo_max) * 5.0, 200.0):
            val /= 1000.0
        elif abs(val) > max(abs(z_topo_max) * 2.5, 45.0) and z_topo_max < 40.0:
            val /= 100.0
        if (z_solo - 0.6) <= val <= (z_topo_max + 0.6):
            cotas_brutas.append(val)

    cotas_brutas.extend([z_solo, z_topo_max])
    cotas_ord = sorted(cotas_brutas)

    # Agrupa níveis muito próximos (< 1,6 m, como "FORRO" e "VIGA DE BORDO") em faixas reais de pavimento
    cotas_limpas: list[float] = [cotas_ord[0]]
    for c in cotas_ord[1:]:
        if c - cotas_limpas[-1] >= 1.6:
            cotas_limpas.append(c)
    if cotas_limpas[-1] < z_topo_max - 0.4:
        cotas_limpas.append(z_topo_max)

    faixas_z: list[tuple[float, float]] = list(zip(cotas_limpas[:-1], cotas_limpas[1:]))
    # Se o IFC tiver só 1 faixa muito alta (> 6,5 m), divide em fatias de ~3,5 m para pegar recuos
    if len(faixas_z) == 1 and (z_topo_max - z_solo) > 6.5:
        n_fatias = max(2, int(round((z_topo_max - z_solo) / 3.5)))
        limites = np.linspace(z_solo, z_topo_max, n_fatias + 1)
        faixas_z = [(float(a), float(b)) for a, b in zip(limites[:-1], limites[1:])]

    contornos: list[tuple[float, float, Polygon]] = []
    for z0, z1 in faixas_z:
        z_mid = 0.5 * (z0 + z1)
        pf = [p for p in fechamentos_no_corpo if p["vmin"][2] <= z_mid + 0.55 and p["vmax"][2] >= z_mid - 0.55]
        if not pf:
            pf = [p for p in fechamentos_no_corpo if p["vmax"][2] >= z0 + 0.35 and p["vmin"][2] <= z1 - 0.35]
        if not pf:
            continue
        u = unary_union([p["poly_2d"].buffer(0.85, join_style=2) for p in pf])
        if isinstance(u, MultiPolygon):
            u = max(u.geoms, key=lambda g: g.area)
        c_bruto = Polygon(u.exterior).buffer(-0.85, join_style=2)
        if isinstance(c_bruto, MultiPolygon):
            c_bruto = max(c_bruto.geoms, key=lambda g: g.area)
        c = remover_muros_soltos_de_divisa(c_bruto, espessura_minima_corpo_m=2.8)
        if not c.is_empty and c.area >= 4.0:
            contornos.append((z0, z1, c))

    return contornos


# Explicação simples da função acima:
# Olha andar por andar do prédio (Térreo, 2º andar, 3º andar, cobertura...) usando
# os níveis reais do IFC e desenha a linha externa exata de cada andar. Assim,
# mesmo quando o 3º andar é menor e recuado, todas as janelas e fachadas de vidro
# dele são encontradas com 100% de fidelidade!


def extrair_modelo_3d_real(caminho_ifc: Path, pasta_saida: Path | None = None) -> ModeloRealExtraido:
    """
    Extrator v2.4 (100% fiel à geometria 3D real do IFC):
    1) Lê paredes estruturais/alvenaria/ACM, lajes/pisos, telhados, fachadas-cortina
       (IfcMember/IfcPlate), pilares, grades, janelas e portas reais (com materiais!);
    2) Calcula o contorno externo REAL de CADA pavimento usando os níveis reais do IFC
       (capturando 100% dos recuos de 2º/3º/Nth andares!);
    3) Identifica portas e janelas externas pela parede hospedeira real no IFC
       (FillsVoids -> IfcWall) e separa automaticamente molduras/folhas opacas
       (imprimíveis em 3D real!) dos vidros transparentes (acetato fosco + LED);
    4) Preserva pisos intermediários expostos na fachada, terraços, coberturas,
       marquises, claraboias e guarda-corpos externos descartando o miolo interno!
    """
    caminho_ifc = Path(caminho_ifc)
    if pasta_saida is None:
        pasta_saida = PASTA_SAIDA / caminho_ifc.stem
    pasta_saida.mkdir(parents=True, exist_ok=True)

    modelo = ifcopenshell.open(str(caminho_ifc))
    mapa_cw = _obter_mapa_curtain_wall(modelo)

    # 1. Seleciona elementos candidatos ignorando tintas, rebocos, contrapisos, ruas e cercas
    paredes_cand = [w for w in modelo.by_type("IfcWall") if not _eh_cosmetico_ou_terreno(w)]
    telhados_cand = [r for r in modelo.by_type("IfcRoof") if not _eh_cosmetico_ou_terreno(r)]
    lajes_cand = [s for s in modelo.by_type("IfcSlab") if not _eh_cosmetico_ou_terreno(s)]
    janelas_cand = [w for w in modelo.by_type("IfcWindow") if not _eh_cosmetico_ou_terreno(w)]
    portas_cand = [d for d in modelo.by_type("IfcDoor") if not _eh_cosmetico_ou_terreno(d)]
    pilares_cand = [c for c in modelo.by_type("IfcColumn") if not _eh_cosmetico_ou_terreno(c)]
    paineis_cand = [p for p in modelo.by_type("IfcPlate") if not _eh_cosmetico_ou_terreno(p)]
    grades_cand = [rg for rg in modelo.by_type("IfcRailing") if not _eh_cosmetico_ou_terreno(rg)]
    # Só inclui IfcMember se forem montantes de fachada cortina (ignora arquivos com dezenas de milhares de barras de gradil!)
    membros_brutos = [mb for mb in modelo.by_type("IfcMember") if not _eh_cosmetico_ou_terreno(mb)]
    membros_cand = [
        mb for mb in membros_brutos
        if (
            int(mb.id()) in mapa_cw
            or any(k in (f"{mb.Name or ''} {getattr(mb, 'ObjectType', '') or ''}").upper() for k in ("MULLION", "MONTANTE", "CURTAIN", "PERFIL"))
        )
        and "UPA_" not in (f"{mb.Name or ''} {getattr(mb, 'ObjectType', '') or ''}").upper()
    ]
    if len(membros_cand) > 2500:
        membros_cand = []

    vistos: set[int] = set()
    todos_cand = []
    for el in paredes_cand + telhados_cand + lajes_cand + janelas_cand + portas_cand + pilares_cand + paineis_cand + grades_cand + membros_cand:
        if el.id() not in vistos:
            vistos.add(el.id())
            todos_cand.append(el)

    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    num_threads = max(1, min(8, os.cpu_count() or 4))
    iterador = ifcopenshell.geom.iterator(settings, modelo, num_threads, include=todos_cand)

    itens_geo: list[dict] = []
    if iterador.initialize():
        while True:
            try:
                shape = iterador.get()
                verts = np.asarray(shape.geometry.verts, dtype=np.float64).reshape(-1, 3)
                faces = np.asarray(shape.geometry.faces, dtype=np.int32).reshape(-1, 3)
                if len(verts) >= 3 and len(faces) >= 1:
                    el = modelo.by_id(shape.id)
                    tipo_el = el.is_a()
                    vmin = verts.min(axis=0)
                    vmax = verts.max(axis=0)
                    from shapely.geometry import MultiPoint
                    poly_2d = MultiPoint(verts[:, :2]).convex_hull
                    if not poly_2d.is_valid or poly_2d.area < 1e-4:
                        poly_2d = box(vmin[0], vmin[1], vmax[0], vmax[1])

                    # Para portas e janelas, separa já na leitura o que é moldura/folha opaca vs. vidro transparente!
                    opaco_mesh = None
                    vidro_mesh = None
                    host_id = None
                    if tipo_el in ("IfcWindow", "IfcDoor"):
                        host_id = _obter_parede_hospedeira_id(el)
                        mats = getattr(shape.geometry, "materials", None)
                        mids = np.asarray(getattr(shape.geometry, "material_ids", []), dtype=np.int32)
                        opaco_mesh, vidro_mesh = _separar_faces_opacas_e_vidro(verts, faces, mats, mids)

                    itens_geo.append(
                        {
                            "id": int(shape.id),
                            "tipo": tipo_el,
                            "nome": el.ObjectType or el.Name or tipo_el,
                            "verts": verts,
                            "faces": faces,
                            "vmin": vmin,
                            "vmax": vmax,
                            "poly_2d": poly_2d,
                            "host_id": host_id,
                            "cw_id": mapa_cw.get(int(shape.id)),
                            "opaco_mesh": opaco_mesh,
                            "vidro_mesh": vidro_mesh,
                        }
                    )
            except Exception:
                pass
            if not iterador.next():
                break

    fechamentos_geo = [i for i in itens_geo if i["tipo"] in ("IfcWall", "IfcWallStandardCase", "IfcPlate")]
    if not fechamentos_geo:
        raise RuntimeError("Nenhuma parede ou fachada válida encontrada no IFC.")

    # 2. Encontra o contorno fechado do corpo PRINCIPAL do edifício (paredes + fachadas cortina, eliminando muros soltos!)
    uniao_p = unary_union([p["poly_2d"].buffer(0.85, join_style=2) for p in fechamentos_geo])
    if isinstance(uniao_p, MultiPolygon):
        uniao_p = max(uniao_p.geoms, key=lambda g: g.area)
    casca_bruta = Polygon(uniao_p.exterior).buffer(-0.85, join_style=2)
    if isinstance(casca_bruta, MultiPolygon):
        casca_bruta = max(casca_bruta.geoms, key=lambda g: g.area)

    # Abertura morfológica de 4,5 m remove muros soltos e pequenos abrigos laterais sem deformar o prédio principal
    corpo_principal = remover_muros_soltos_de_divisa(casca_bruta, espessura_minima_corpo_m=4.5)
    corpo_principal = corpo_principal.simplify(0.25, preserve_topology=True)
    if isinstance(corpo_principal, MultiPolygon):
        corpo_principal = max(corpo_principal.geoms, key=lambda g: g.area)
    if not corpo_principal.exterior.is_ccw:
        corpo_principal = Polygon(list(corpo_principal.exterior.coords)[::-1])

    # Calcula cota real do solo do prédio principal (percentil 5% dos fechamentos dentro do corpo principal)
    paredes_no_corpo = [p for p in fechamentos_geo if corpo_principal.buffer(1.2).intersects(p["poly_2d"])]
    z_solo = float(np.percentile([p["vmin"][2] for p in paredes_no_corpo], 5))
    z_topo_max = float(max(p["vmax"][2] for p in paredes_no_corpo))
    altura_total_m = z_topo_max - z_solo

    # Contornos externos REAIS por pavimento (cada andar do IFC tem sua própria casca externa!)
    contornos_por_z = _calcular_contornos_por_pavimento(modelo, paredes_no_corpo, z_solo, z_topo_max)

    def _toca_contorno_externo(poly, z_min: float, z_max: float, tol_m: float = 0.90) -> bool:
        """Verifica se o elemento toca a linha externa de algum pavimento na sua faixa de altura."""
        z_mid = 0.5 * (z_min + z_max)
        for z0, z1, cont in contornos_por_z:
            if (z0 - 0.35) <= z_mid <= (z1 + 0.35) or (z_max >= z0 + 0.35 and z_min <= z1 - 0.35):
                if cont.exterior.distance(poly) <= tol_m:
                    return True
        return False

    # 3A. Primeira passada: classifica PAREDES EXTERNAS e FACHADAS-CORTINA externas (para saber os IDs exatos!)
    elementos_brutos: list[tuple[str, dict]] = []
    paredes_externas_ids: set[int] = set()
    cw_externas_ids: set[int] = set()
    paredes_mantidas = 0
    paredes_descartadas = 0

    for item in itens_geo:
        if item["tipo"] not in ("IfcWall", "IfcWallStandardCase"):
            continue
        nome_up = item["nome"].upper()
        z_min, z_max = float(item["vmin"][2]), float(item["vmax"][2])
        poly = item["poly_2d"]

        if not corpo_principal.buffer(0.55).contains(poly.centroid):
            paredes_descartadas += 1
            continue

        eh_externa = _toca_contorno_externo(poly, z_min, z_max, tol_m=0.85)

        # Paredes de cobertura (platibandas em degrau, muretas de claraboia, barrilete) e ACM entram sempre
        if "ACM" in nome_up or z_min >= (z_solo + altura_total_m * 0.58):
            eh_externa = True

        # Descarta drywall, banheiros ou divisórias marcadas como interiores, exceto se literalmente na borda externa
        if any(k in nome_up for k in ("DRYWALL", "INTERIOR", "PARTITION", "BATH")):
            if not _toca_contorno_externo(poly, z_min, z_max, tol_m=0.22):
                eh_externa = False

        if eh_externa:
            elementos_brutos.append(("parede_externa", item))
            paredes_externas_ids.add(item["id"])
            paredes_mantidas += 1
        else:
            paredes_descartadas += 1

    # Descobre quais IfcCurtainWall inteiras ficam na casca externa (se algum painel/montante toca o contorno externo do seu andar!)
    for item in itens_geo:
        cw_id = item.get("cw_id")
        if cw_id is not None and item["tipo"] in ("IfcPlate", "IfcMember"):
            if _toca_contorno_externo(item["poly_2d"], float(item["vmin"][2]), float(item["vmax"][2]), tol_m=0.95):
                cw_externas_ids.add(cw_id)

    tem_curtain_wall = any(i["tipo"] == "IfcPlate" for i in itens_geo)

    # 3B. Segunda passada: classifica LAJES/PISOS, TELHADOS, MARQUISES, CLARABOIAS, GRADES, PILARES, MONTANTES, JANELAS E PORTAS!
    for item in itens_geo:
        tipo = item["tipo"]
        if tipo in ("IfcWall", "IfcWallStandardCase"):
            continue
        nome_up = item["nome"].upper()
        z_min = float(item["vmin"][2])
        z_max = float(item["vmax"][2])
        poly = item["poly_2d"]

        # Descarta qualquer objeto completamente fora da vizinhança do prédio principal
        if not corpo_principal.buffer(6.5).intersects(poly):
            continue

        # B) TELHADOS, MARQUISES, CLARABOIAS, TERRAÇOS E PISOS INTERMEDIÁRIOS EXPOSTOS (IfcRoof e IfcSlab)
        if tipo in ("IfcRoof", "IfcSlab"):
            # Ignora pisos térreos e calçadas junto ao chão
            if z_min < z_solo + 1.5:
                continue

            # Ignora revestimentos internos decorativos finos (ex: piso de madeira interno sobre laje)
            if "WOOD" in nome_up or "RECEPTION" in nome_up:
                continue

            if not corpo_principal.buffer(1.2).intersects(poly):
                continue

            dz_laje = z_max - z_min
            area_tot = max(poly.area, 1e-4)
            area_fora = poly.difference(corpo_principal.buffer(0.15)).area
            fracao_fora = area_fora / area_tot
            eh_topo_predio = z_max >= (z_topo_max - 1.6)

            # Verifica se existe outra laje/telhado cobrindo esta laje por cima
            lajes_acima = [
                outro["poly_2d"] for outro in itens_geo
                if outro["tipo"] in ("IfcSlab", "IfcRoof")
                and outro["id"] != item["id"]
                and float(outro["vmin"][2]) > z_max + 0.6
                and outro["poly_2d"].area >= 10.0
            ]
            if lajes_acima:
                coberta_acima = unary_union(lajes_acima)
                area_exposta = poly.difference(coberta_acima.buffer(0.2)).area
                fracao_exposta = area_exposta / area_tot
            else:
                fracao_exposta = 1.0

            if "TRANSLUCIDA" in nome_up or "CLARABOIA" in nome_up:
                elementos_brutos.append(("claraboia", item))
            elif fracao_fora >= 0.38 and area_fora >= 1.5 and dz_laje <= 1.2 and ("TELHADO" in nome_up or "LAJE" in nome_up or "FLOOR" in nome_up):
                elementos_brutos.append(("marquise", item))
            elif tipo == "IfcRoof" or "TELHADO" in nome_up or eh_topo_predio or (fracao_exposta >= 0.25 and area_tot >= 15.0):
                elementos_brutos.append(("cobertura", item))
            elif area_tot >= 15.0 and (z_min >= z_solo + 2.2) and tem_curtain_wall:
                # Laje estrutural de piso intermediário visível na fachada (entre o 1º e 2º andar de pele de vidro!)
                elementos_brutos.append(("laje_pavimento", item))

        # C) GRADES E GUARDA-CORPOS EXTERNOS DE TERRAÇO/SACADA (IfcRailing)
        elif tipo == "IfcRailing":
            dz_grade = z_max - z_min
            if dz_grade <= 1.65 and z_min >= z_solo + 2.0 and corpo_principal.buffer(1.5).intersects(poly):
                elementos_brutos.append(("grade", item))

        # D) MONTANTES DE FACHADA CORTINA E PILARES EXTERNOS (IfcMember e IfcColumn)
        elif tipo in ("IfcMember", "IfcColumn"):
            if corpo_principal.buffer(2.5).intersects(poly):
                eh_ext_est = (
                    tipo == "IfcColumn"
                    or (item.get("cw_id") in cw_externas_ids)
                    or _toca_contorno_externo(poly, z_min, z_max, tol_m=0.95)
                )
                if eh_ext_est:
                    elementos_brutos.append(("parede_externa", item))

        # E) PAINÉIS DE VIDRO DE FACHADA CORTINA (IfcPlate)
        elif tipo == "IfcPlate":
            if (item.get("cw_id") in cw_externas_ids) or _toca_contorno_externo(poly, z_min, z_max, tol_m=0.95):
                elementos_brutos.append(("esquadria", item))

        # F) JANELAS E PORTAS EXTERNAS REAIS (IfcWindow e IfcDoor):
        #    Identificadas pela parede hospedeira externa REAL no IFC + posição na casca externa,
        #    e separadas em MOLDURA/PORTA 3D + VIDRO transparente!
        elif tipo in ("IfcWindow", "IfcDoor"):
            host_id = item.get("host_id")
            if host_id is not None:
                eh_ext_ab = (host_id in paredes_externas_ids) and _toca_contorno_externo(poly, z_min, z_max, tol_m=0.85)
            else:
                eh_ext_ab = _toca_contorno_externo(poly, z_min, z_max, tol_m=0.45)

            if eh_ext_ab:
                opaco = item.get("opaco_mesh")
                vidro = item.get("vidro_mesh")
                papel_opaco = "moldura_porta" if tipo == "IfcDoor" else "moldura_janela"
                if opaco is not None:
                    v_op, f_op = opaco
                    elementos_brutos.append(
                        (
                            papel_opaco,
                            {
                                **item,
                                "verts": v_op,
                                "faces": f_op,
                                "vmin": v_op.min(axis=0),
                                "vmax": v_op.max(axis=0),
                            },
                        )
                    )
                if vidro is not None:
                    v_vd, f_vd = vidro
                    elementos_brutos.append(
                        (
                            "esquadria",
                            {
                                **item,
                                "verts": v_vd,
                                "faces": f_vd,
                                "vmin": v_vd.min(axis=0),
                                "vmax": v_vd.max(axis=0),
                            },
                        )
                    )
                elif tipo == "IfcWindow":
                    # Janela sem material transparente explícito: mantém também na lista de acetato/vidro
                    elementos_brutos.append(("esquadria", item))

    if not elementos_brutos:
        raise RuntimeError("Nenhum elemento externo 3D foi classificado neste IFC.")

    # 4. Zera todas as coordenadas na origem (min_x, min_y, z_solo) para trabalhar sempre positivo
    todos_v = np.vstack([it["verts"] for _, it in elementos_brutos])
    min_x = float(todos_v[:, 0].min())
    min_y = float(todos_v[:, 1].min())
    max_x = float(todos_v[:, 0].max())
    max_y = float(todos_v[:, 1].max())
    max_z = float(todos_v[:, 2].max())

    elementos_finais: list[ElementoMalha3D] = []
    for papel, it in elementos_brutos:
        v_rel = it["verts"].copy()
        v_rel[:, 0] -= min_x
        v_rel[:, 1] -= min_y
        v_rel[:, 2] = np.maximum(0.0, v_rel[:, 2] - z_solo)
        vmin = tuple(round(float(x), 4) for x in v_rel.min(axis=0))
        vmax = tuple(round(float(x), 4) for x in v_rel.max(axis=0))
        elementos_finais.append(
            ElementoMalha3D(
                papel=papel,
                nome_ifc=it["nome"],
                vertices_m=v_rel,
                faces=it["faces"].copy(),
                vmin_m=vmin,
                vmax_m=vmax,
            )
        )

    poligono_base_rel = [
        (round(float(x) - min_x, 3), round(float(y) - min_y, 3))
        for x, y in list(corpo_principal.exterior.coords)[:-1]
    ]

    return ModeloRealExtraido(
        arquivo_origem=caminho_ifc.name,
        origem_xyz_m=(round(min_x, 3), round(min_y, 3), round(z_solo, 3)),
        dimensoes_m=(round(max_x - min_x, 3), round(max_y - min_y, 3), round(max_z - z_solo, 3)),
        poligono_base_xy_m=poligono_base_rel,
        total_elementos_lidos=len(itens_geo),
        paredes_externas_mantidas=paredes_mantidas,
        paredes_internas_descartadas=paredes_descartadas,
        elementos=elementos_finais,
    )


# Explicação simples da função acima:
# É o extrator 3D real v2.4: lê TODOS os andares separadamente (sem perder o 3º andar
# recuado!), encontra portas e janelas externas pela parede real onde estão encaixadas,
# separa molduras/folhas de porta 3D dos vidros transparentes e mantém pisos, coberturas,
# marquises, claraboias e grades com fidelidade total ao IFC!


# ==============================================================================
# EVOLUÇÃO v3.0 — MODO 2: EXTRATOR COMPLETO COM INTERIOR (PAVIMENTOS EMPILHÁVEIS)
# (Mantém TODAS as paredes internas, pisos inteiros, escadas, rampas, portas,
#  janelas + quadriculados, banheiros, recepção, aparelhos de Pilates e esteiras!)
# ==============================================================================

PALAVRAS_IGNORAR_INTERIOR = (
    "GRADIL",
    "CERCA",
    "PORTÃO",
    "PORTAO",
    "NÃO APARECE",
    "NAO APARECE",
    "PINTURA",
    "REBOCO",
    "CHAPISCO",
    "MASSA",
    "GRAMA",
    "BRITA",
    "PLATAFORMA",
    "CALÇADA",
    "CALCADA",
    "STREET",
    "ROAD",
    "PARKING",
)


def _eh_terreno_ou_ruido_interior(elemento) -> bool:
    """Descarta apenas ruas, vagas de estacionamento, cercas de terreno e camadas de tinta."""
    texto = f"{elemento.Name or ''} {getattr(elemento, 'ObjectType', '') or ''}".upper()
    return any(p in texto for p in PALAVRAS_IGNORAR_INTERIOR)


# Explicação simples da função acima:
# No Modo 2 (com interior), queremos aproveitar quase TUDO do prédio — então esta
# função só limpa rua, grama, vaga de estacionamento e tinta fina, mantendo escadas,
# pisos internos, paredes internas, banheiros e móveis!


def extrair_modelo_3d_completo_com_interior(caminho_ifc: Path, pasta_saida: Path | None = None) -> ModeloRealExtraido:
    """
    Extrator v3.0 (Modo 2 — Pavimentos Empilháveis com Interior Completo):
    1) Lê TODAS as paredes (externas + internas), pisos inteiros, telhados,
       fachadas-cortina (IfcMember/IfcPlate), pilares, escadas, rampas, grades,
       janelas, portas, móveis (IfcFurnishingElement), louças (IfcFlowTerminal)
       e equipamentos/detalhes (IfcBuildingElementProxy: esteiras, elípticos,
       quadriculados 2x2 de janela);
    2) Filtra tudo pelo contorno do prédio principal (removendo rua/estacionamento);
    3) Detecta automaticamente os planos horizontais de corte de cada pavimento
       (na face inferior de cada laje estrutural!) para montar bandejas empilháveis
       que levantam com a mão sem nenhuma sobreposição!
    """
    caminho_ifc = Path(caminho_ifc)
    if pasta_saida is None:
        pasta_saida = PASTA_SAIDA / caminho_ifc.stem
    pasta_saida.mkdir(parents=True, exist_ok=True)

    modelo = ifcopenshell.open(str(caminho_ifc))
    mapa_cw = _obter_mapa_curtain_wall(modelo)

    # 1. Coleta TODOS os elementos arquitetônicos e de mobiliário/equipamentos internos
    classes_arq = (
        "IfcWall",
        "IfcRoof",
        "IfcSlab",
        "IfcColumn",
        "IfcBeam",
        "IfcPlate",
        "IfcWindow",
        "IfcDoor",
        "IfcRailing",
        "IfcStairFlight",
        "IfcRamp",
    )
    classes_mob = (
        "IfcFurnishingElement",
        "IfcFlowTerminal",
        "IfcBuildingElementProxy",
    )

    vistos: set[int] = set()
    cand_arq = []
    for cls in classes_arq:
        for el in modelo.by_type(cls):
            if el.id() not in vistos and not _eh_terreno_ou_ruido_interior(el):
                vistos.add(el.id())
                cand_arq.append(el)

    # Inclui montantes de fachada-cortina (IfcMember) sem estourar em gradis gigantes
    membros_brutos = [mb for mb in modelo.by_type("IfcMember") if not _eh_terreno_ou_ruido_interior(mb)]
    membros_cand = [
        mb for mb in membros_brutos
        if (
            int(mb.id()) in mapa_cw
            or any(k in (f"{mb.Name or ''} {getattr(mb, 'ObjectType', '') or ''}").upper() for k in ("MULLION", "MONTANTE", "CURTAIN", "PERFIL"))
        )
        and "UPA_" not in (f"{mb.Name or ''} {getattr(mb, 'ObjectType', '') or ''}").upper()
    ]
    if len(membros_cand) <= 2500:
        for mb in membros_cand:
            if mb.id() not in vistos:
                vistos.add(mb.id())
                cand_arq.append(mb)

    cand_mob = []
    for cls in classes_mob:
        for el in modelo.by_type(cls):
            if el.id() not in vistos and not _eh_terreno_ou_ruido_interior(el):
                vistos.add(el.id())
                cand_mob.append(el)

    num_threads = max(1, min(8, os.cpu_count() or 4))

    def _ler_geometrias(lista_els: list, deflexao_m: float | None = None) -> list[dict]:
        if not lista_els:
            return []
        st = ifcopenshell.geom.settings()
        st.set(st.USE_WORLD_COORDS, True)
        if deflexao_m is not None:
            try:
                st.set("mesher-linear-deflection", deflexao_m)
                st.set("mesher-angular-deflection", 0.65)
            except Exception:
                pass
        it = ifcopenshell.geom.iterator(st, modelo, num_threads, include=lista_els)
        saida_g: list[dict] = []
        if it.initialize():
            while True:
                try:
                    shape = it.get()
                    verts = np.asarray(shape.geometry.verts, dtype=np.float64).reshape(-1, 3)
                    faces = np.asarray(shape.geometry.faces, dtype=np.int32).reshape(-1, 3)
                    if len(verts) >= 3 and len(faces) >= 1:
                        el = modelo.by_id(shape.id)
                        tipo_el = el.is_a()
                        vmin = verts.min(axis=0)
                        vmax = verts.max(axis=0)
                        from shapely.geometry import MultiPoint
                        poly_2d = MultiPoint(verts[:, :2]).convex_hull
                        if not poly_2d.is_valid or poly_2d.area < 1e-4:
                            poly_2d = box(vmin[0], vmin[1], vmax[0], vmax[1])
                        opaco_mesh = None
                        vidro_mesh = None
                        if tipo_el in ("IfcWindow", "IfcDoor"):
                            mats = getattr(shape.geometry, "materials", None)
                            mids = np.asarray(getattr(shape.geometry, "material_ids", []), dtype=np.int32)
                            opaco_mesh, vidro_mesh = _separar_faces_opacas_e_vidro(verts, faces, mats, mids)
                        saida_g.append(
                            {
                                "id": int(shape.id),
                                "tipo": tipo_el,
                                "nome": el.ObjectType or el.Name or tipo_el,
                                "verts": verts,
                                "faces": faces,
                                "vmin": vmin,
                                "vmax": vmax,
                                "poly_2d": poly_2d,
                                "opaco_mesh": opaco_mesh,
                                "vidro_mesh": vidro_mesh,
                            }
                        )
                except Exception:
                    pass
                if not it.next():
                    break
        return saida_g

    itens_arq = _ler_geometrias(cand_arq, deflexao_m=None)
    # Usa deflexão de 2,5 cm em móveis/louças curvos (na escala 1:100 isso é 0,25 mm — ultra rápido e nítido!)
    itens_mob = _ler_geometrias(cand_mob, deflexao_m=0.025)
    itens_geo = itens_arq + itens_mob

    fechamentos_geo = [i for i in itens_arq if i["tipo"] in ("IfcWall", "IfcWallStandardCase", "IfcPlate")]
    if not fechamentos_geo:
        raise RuntimeError("Nenhuma parede ou fachada válida encontrada no IFC.")

    # 2. Encontra o contorno principal do prédio (elimina ruas, calçadas e objetos perdidos no terreno)
    uniao_p = unary_union([p["poly_2d"].buffer(0.85, join_style=2) for p in fechamentos_geo])
    if isinstance(uniao_p, MultiPolygon):
        uniao_p = max(uniao_p.geoms, key=lambda g: g.area)
    casca_bruta = Polygon(uniao_p.exterior).buffer(-0.85, join_style=2)
    if isinstance(casca_bruta, MultiPolygon):
        casca_bruta = max(casca_bruta.geoms, key=lambda g: g.area)

    corpo_principal = remover_muros_soltos_de_divisa(casca_bruta, espessura_minima_corpo_m=4.5)
    corpo_principal = corpo_principal.simplify(0.25, preserve_topology=True)
    if isinstance(corpo_principal, MultiPolygon):
        corpo_principal = max(corpo_principal.geoms, key=lambda g: g.area)
    if not corpo_principal.exterior.is_ccw:
        corpo_principal = Polygon(list(corpo_principal.exterior.coords)[::-1])

    paredes_no_corpo = [p for p in fechamentos_geo if corpo_principal.buffer(1.2).intersects(p["poly_2d"])]
    z_solo = float(np.percentile([p["vmin"][2] for p in paredes_no_corpo], 5))
    z_topo_max = float(max(p["vmax"][2] for p in paredes_no_corpo))

    # 3. Classifica TODOS os elementos reais dentro do edifício (externos + internos + móveis!)
    elementos_brutos: list[tuple[str, dict]] = []
    lajes_estruturais_z: list[float] = []
    paredes_mantidas = 0

    for item in itens_geo:
        tipo = item["tipo"]
        nome_up = item["nome"].upper()
        z_min, z_max = float(item["vmin"][2]), float(item["vmax"][2])
        poly = item["poly_2d"]

        # Descarta apenas objetos fora da área do prédio principal
        if not corpo_principal.buffer(2.8).intersects(poly):
            continue

        if tipo in ("IfcWall", "IfcWallStandardCase"):
            if corpo_principal.buffer(0.65).contains(poly.centroid):
                elementos_brutos.append(("parede_completa", item))
                paredes_mantidas += 1

        elif tipo in ("IfcColumn", "IfcBeam", "IfcMember"):
            if corpo_principal.buffer(1.8).intersects(poly):
                elementos_brutos.append(("parede_completa", item))

        elif tipo in ("IfcSlab", "IfcRoof"):
            # Ignora pisos gigantes de terreno/rua no nível zero (muito maiores que o prédio!)
            if z_max <= z_solo + 0.15 and poly.area > corpo_principal.area * 1.15:
                continue
            if z_min < z_solo - 0.8:
                continue
            if not corpo_principal.buffer(1.2).intersects(poly):
                continue

            if "TRANSLUCIDA" in nome_up or "CLARABOIA" in nome_up:
                elementos_brutos.append(("claraboia", item))
            elif "LANDING" in nome_up or "PATAMAR" in nome_up or "RECEPTION" in nome_up or "WOOD" in nome_up:
                elementos_brutos.append(("piso_interno", item))
            else:
                elementos_brutos.append(("laje_estrutural", item))
                # Registra a face inferior de cada laje estrutural elevada como plano natural de empilhamento!
                if poly.area >= 15.0 and z_min >= z_solo + 1.8:
                    lajes_estruturais_z.append(z_min)

        elif tipo in ("IfcStairFlight", "IfcRamp"):
            elementos_brutos.append(("escada", item))

        elif tipo == "IfcRailing":
            if corpo_principal.buffer(1.5).intersects(poly):
                elementos_brutos.append(("grade", item))

        elif tipo == "IfcPlate":
            elementos_brutos.append(("esquadria", item))

        elif tipo in ("IfcWindow", "IfcDoor"):
            opaco = item.get("opaco_mesh")
            vidro = item.get("vidro_mesh")
            papel_op = "moldura_porta" if tipo == "IfcDoor" else "moldura_janela"
            if opaco is not None:
                v_op, f_op = opaco
                elementos_brutos.append((papel_op, {**item, "verts": v_op, "faces": f_op, "vmin": v_op.min(axis=0), "vmax": v_op.max(axis=0)}))
            if vidro is not None:
                v_vd, f_vd = vidro
                elementos_brutos.append(("esquadria", {**item, "verts": v_vd, "faces": f_vd, "vmin": v_vd.min(axis=0), "vmax": v_vd.max(axis=0)}))

        elif tipo in ("IfcFurnishingElement", "IfcFlowTerminal", "IfcBuildingElementProxy"):
            # Ignora objetos planos sem altura (ex: marcações no chão)
            if (z_max - z_min) < 0.04:
                continue
            if any(k in nome_up for k in ("MUNTIN", "TRIM-WINDOW")):
                elementos_brutos.append(("moldura_janela", item))
            else:
                elementos_brutos.append(("mobiliario", item))

    if not elementos_brutos:
        raise RuntimeError("Nenhum elemento 3D válido encontrado no IFC no modo completo com interior.")

    # 4. Zera coordenadas em (min_x, min_y, z_solo)
    todos_v = np.vstack([it["verts"] for _, it in elementos_brutos])
    min_x = float(todos_v[:, 0].min())
    min_y = float(todos_v[:, 1].min())
    max_x = float(todos_v[:, 0].max())
    max_y = float(todos_v[:, 1].max())
    max_z = float(todos_v[:, 2].max())

    elementos_finais: list[ElementoMalha3D] = []
    for papel, it in elementos_brutos:
        v_rel = it["verts"].copy()
        v_rel[:, 0] -= min_x
        v_rel[:, 1] -= min_y
        v_rel[:, 2] = np.maximum(0.0, v_rel[:, 2] - z_solo)
        vmin = tuple(round(float(x), 4) for x in v_rel.min(axis=0))
        vmax = tuple(round(float(x), 4) for x in v_rel.max(axis=0))
        elementos_finais.append(
            ElementoMalha3D(
                papel=papel,
                nome_ifc=it["nome"],
                vertices_m=v_rel,
                faces=it["faces"].copy(),
                vmin_m=vmin,
                vmax_m=vmax,
            )
        )

    # 5. Calcula os planos horizontais reais de corte para empilhar os pavimentos (agrupando lajes vizinhas < 0,8 m)
    alt_rel_max = max(0.5, max_z - z_solo)
    cortes_ord = sorted(max(0.0, z - z_solo) for z in lajes_estruturais_z if (z - z_solo) >= 1.8)
    cortes_limpos: list[float] = [0.0]
    for c in cortes_ord:
        if c - cortes_limpos[-1] >= 1.4:
            cortes_limpos.append(round(c, 4))

    # Se não achou lajes elevadas intermediárias, usa um único pavimento + cobertura
    if len(cortes_limpos) == 1:
        cortes_limpos.append(round(alt_rel_max, 4))
    elif alt_rel_max - cortes_limpos[-1] >= 0.15:
        cortes_limpos.append(round(alt_rel_max + 0.05, 4))

    niveis_pavimentos: list[tuple[str, float, float]] = []
    for idx_n, (za, zb) in enumerate(zip(cortes_limpos[:-1], cortes_limpos[1:])):
        eh_ultimo = (idx_n == len(cortes_limpos) - 2)
        if eh_ultimo and (zb - za) <= 1.25:
            nome_n = "Cobertura"
        else:
            nome_n = f"Pavimento {idx_n + 1}"
        niveis_pavimentos.append((nome_n, round(za, 4), round(zb, 4)))

    poligono_base_rel = [
        (round(float(x) - min_x, 3), round(float(y) - min_y, 3))
        for x, y in list(corpo_principal.exterior.coords)[:-1]
    ]

    return ModeloRealExtraido(
        arquivo_origem=caminho_ifc.name,
        origem_xyz_m=(round(min_x, 3), round(min_y, 3), round(z_solo, 3)),
        dimensoes_m=(round(max_x - min_x, 3), round(max_y - min_y, 3), round(alt_rel_max, 3)),
        poligono_base_xy_m=poligono_base_rel,
        total_elementos_lidos=len(itens_geo),
        paredes_externas_mantidas=paredes_mantidas,
        paredes_internas_descartadas=0,
        elementos=elementos_finais,
        niveis_pavimentos_m=niveis_pavimentos,
        com_interior=True,
    )


# Explicação simples da função acima:
# É o novo extrator v3.0 do Modo 2 (com interior completo): em vez de jogar o miolo
# fora, ele traz TODAS as paredes internas, pisos inteiros, escadas, portas, janelas,
# banheiros, recepção, aparelhos de Pilates e esteiras, e marca exatamente a altura
# de cada laje para fatiarmos o prédio em andares empilháveis desmontáveis!
