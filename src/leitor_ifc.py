"""
================================================================================
ARQUIVO: src/leitor_ifc.py
PARA QUE SERVE:
    Este arquivo faz o "raio-X" completo de qualquer arquivo .ifc antes de
    começarmos a cortar ou gerar peças 3D.

    Ele lê o modelo do prédio e responde automaticamente às perguntas mais
    importantes para planejar uma maquete profissional na Bambu Lab A1:
    1) Quantos andares existem e qual é a altura de cada um?
    2) Quais são as medidas reais da construção (largura, profundidade e altura)?
    3) Quais peças existem no arquivo (paredes, janelas, portas, lajes,
       telhados, guarda-corpos, móveis, etc.)?
    4) O arquiteto preencheu quais paredes são "externas" (IsExternal) ou
       vamos precisar identificar a casca externa automaticamente por geometria?
    5) Como fica o tamanho da maquete em várias escalas (1:50, 1:100, etc.) e
       quantas mesas da Bambu A1 seriam necessárias?

    Além do relatório em texto/JSON, ele também desenha uma pré-visualização
    rápida (vista de cima e de frente) em PNG para conferirmos o prédio.
================================================================================
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element as ifc_elem
import ifcopenshell.util.unit as ifc_unit
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.config import PASTA_SAIDA, obter_configuracao_padrao


# Classes principais que formam o corpo visível de um prédio na maquete
CLASSES_PRINCIPAIS = (
    "IfcWall",
    "IfcWallStandardCase",
    "IfcCurtainWall",
    "IfcSlab",
    "IfcRoof",
    "IfcWindow",
    "IfcDoor",
    "IfcRailing",
    "IfcColumn",
    "IfcBeam",
    "IfcStair",
    "IfcStairFlight",
    "IfcRamp",
    "IfcCovering",
    "IfcMember",
    "IfcPlate",
    "IfcBuildingElementProxy",
)

# Classes que normalmente são descartadas numa maquete de fachada externa
CLASSES_INTERIOR_OU_AUXILIARES = (
    "IfcFurnishingElement",
    "IfcFurniture",
    "IfcSpace",
    "IfcFlowTerminal",
    "IfcFlowSegment",
    "IfcFlowFitting",
    "IfcDistributionElement",
    "IfcOpeningElement",
)


def verificar_is_external(elemento) -> str:
    """
    Consulta as propriedades (Psets) de um elemento IFC para descobrir se ele
    foi marcado pelo arquiteto como externo ('True'), interno ('False') ou
    se ficou sem preenchimento ('nao_informado').
    """
    try:
        psets = ifc_elem.get_psets(elemento)
        for dados_pset in psets.values():
            if not isinstance(dados_pset, dict):
                continue
            for chave, valor in dados_pset.items():
                if chave.lower() == "isexternal":
                    if valor is True:
                        return "externo"
                    if valor is False:
                        return "interno"
    except Exception:
        pass
    return "nao_informado"


# Explicação simples da função acima:
# Procura dentro da ficha técnica de cada parede/janela/porta se o programa de
# arquitetura marcou "isso fica do lado de fora do prédio" ou não.


def coletar_pavimentos(modelo) -> list[dict]:
    """Lê todos os pavimentos (IfcBuildingStorey) ordenados do térreo para o topo."""
    fator_metros = ifc_unit.calculate_unit_scale(modelo)
    pavimentos = []

    for andar in modelo.by_type("IfcBuildingStorey"):
        elevacao_bruta = andar.Elevation if andar.Elevation is not None else 0.0
        elevacao_m = float(elevacao_bruta) * fator_metros
        elementos_no_andar = ifc_elem.get_decomposition(andar)
        pavimentos.append(
            {
                "nome": andar.Name or "(sem nome)",
                "elevacao_m": round(elevacao_m, 3),
                "qtd_elementos": len(elementos_no_andar),
            }
        )

    pavimentos.sort(key=lambda item: item["elevacao_m"])

    # Calcula a distância (pé-direito aproximado) entre um pavimento e o próximo
    for i in range(len(pavimentos) - 1):
        diff = pavimentos[i + 1]["elevacao_m"] - pavimentos[i]["elevacao_m"]
        pavimentos[i]["altura_ate_proximo_m"] = round(diff, 3)
    if pavimentos:
        pavimentos[-1]["altura_ate_proximo_m"] = None

    return pavimentos


# Explicação simples da função acima:
# Lista todos os andares do prédio em ordem de altura (do chão até a cobertura)
# e calcula a distância aproximada entre um andar e outro.


def calcular_geometria_e_dimensoes(modelo) -> dict:
    """
    Converte os elementos arquitetônicos principais do IFC em pontos 3D reais
    (em metros) para medir com precisão a largura, profundidade e altura do prédio
    e guardar uma nuvem simplificada para desenhar o preview 2D.
    """
    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)

    pontos_por_tipo: dict[str, list[np.ndarray]] = {
        "paredes": [],
        "lajes_telhado": [],
        "janelas_portas": [],
        "outros": [],
    }
    caixas_elementos: list[tuple[str, np.ndarray, np.ndarray]] = []
    falhas_geometria = 0
    total_processados = 0

    # Seleciona apenas os elementos construtivos principais (exclui terreno/site e espaços vazios)
    candidatos = []
    for classe in CLASSES_PRINCIPAIS:
        try:
            candidatos.extend(modelo.by_type(classe))
        except Exception:
            continue

    # Remove duplicatas preservando a ordem (pois IfcWallStandardCase herda de IfcWall)
    vistos = set()
    elementos_unicos = []
    for el in candidatos:
        if el.id() not in vistos:
            vistos.add(el.id())
            elementos_unicos.append(el)

    if elementos_unicos:
        iterador = ifcopenshell.geom.iterator(settings, modelo, include=elementos_unicos)
        if iterador.initialize():
            while True:
                try:
                    shape = iterador.get()
                    verts = np.asarray(shape.geometry.verts, dtype=np.float64).reshape(-1, 3)
                    if len(verts) > 0:
                        total_processados += 1
                        el = modelo.by_id(shape.id)
                        tipo = el.is_a()
                        vmin = verts.min(axis=0)
                        vmax = verts.max(axis=0)
                        caixas_elementos.append((tipo, vmin, vmax))

                        # Amostra até 40 vértices por elemento para deixar o desenho leve e rápido
                        passo = max(1, len(verts) // 40)
                        amostra = verts[::passo]

                        if tipo in ("IfcWall", "IfcWallStandardCase", "IfcCurtainWall"):
                            pontos_por_tipo["paredes"].append(amostra)
                        elif tipo in ("IfcSlab", "IfcRoof"):
                            pontos_por_tipo["lajes_telhado"].append(amostra)
                        elif tipo in ("IfcWindow", "IfcDoor"):
                            pontos_por_tipo["janelas_portas"].append(amostra)
                        else:
                            pontos_por_tipo["outros"].append(amostra)
                except Exception:
                    falhas_geometria += 1

                if not iterador.next():
                    break

    if not caixas_elementos:
        return {
            "total_geometrias_validas": 0,
            "falhas_geometria": falhas_geometria,
            "dimensoes_m": None,
            "pontos_por_tipo": pontos_por_tipo,
        }

    todos_min = np.vstack([c[1] for c in caixas_elementos])
    todos_max = np.vstack([c[2] for c in caixas_elementos])

    bbox_min = todos_min.min(axis=0)
    bbox_max = todos_max.max(axis=0)
    tamanho = bbox_max - bbox_min

    # Também calcula o núcleo sem possíveis objetos perdidos muito longe (percentil 1% a 99%)
    centros = (todos_min + todos_max) / 2.0
    p01 = np.percentile(centros, 1, axis=0)
    p99 = np.percentile(centros, 99, axis=0)
    margem = np.maximum((p99 - p01) * 0.25, 2.0)
    dentro = np.all((centros >= p01 - margem) & (centros <= p99 + margem), axis=1)
    if np.any(dentro):
        nucleo_min = todos_min[dentro].min(axis=0)
        nucleo_max = todos_max[dentro].max(axis=0)
        tamanho_nucleo = nucleo_max - nucleo_min
    else:
        nucleo_min, nucleo_max, tamanho_nucleo = bbox_min, bbox_max, tamanho

    return {
        "total_geometrias_validas": total_processados,
        "falhas_geometria": falhas_geometria,
        "dimensoes_m": {
            "largura_x_m": round(float(tamanho[0]), 3),
            "profundidade_y_m": round(float(tamanho[1]), 3),
            "altura_z_m": round(float(tamanho[2]), 3),
            "min_xyz_m": [round(float(v), 3) for v in bbox_min],
            "max_xyz_m": [round(float(v), 3) for v in bbox_max],
        },
        "dimensoes_nucleo_m": {
            "largura_x_m": round(float(tamanho_nucleo[0]), 3),
            "profundidade_y_m": round(float(tamanho_nucleo[1]), 3),
            "altura_z_m": round(float(tamanho_nucleo[2]), 3),
        },
        "pontos_por_tipo": pontos_por_tipo,
    }


# Explicação simples da função acima:
# Abre a geometria 3D real de todas as paredes, lajes, janelas e telhados do IFC,
# mede exatamente quantos metros o prédio tem de largura, profundidade e altura,
# e guarda pontos suficientes para desenharmos uma imagem dele de cima e de frente.


def simular_escalas(dimensoes_m: dict) -> list[dict]:
    """
    Calcula o tamanho final da maquete em várias escalas arquitetônicas comuns
    e mostra quantos módulos de 240 mm seriam necessários na Bambu Lab A1.
    """
    cfg_a1, _ = obter_configuracao_padrao()
    lx = dimensoes_m["largura_x_m"] * 1000.0      # converte metros -> mm
    ly = dimensoes_m["profundidade_y_m"] * 1000.0
    lz = dimensoes_m["altura_z_m"] * 1000.0

    escalas = [25, 50, 75, 100, 150, 200]
    tabela = []
    for esc in escalas:
        mx = lx / esc
        my = ly / esc
        mz = lz / esc
        # Quantas divisões horizontais/verticais precisaria para caber em 240 x 240 mm
        div_x = max(1, int(np.ceil(mx / cfg_a1.area_segura_x_mm)))
        div_y = max(1, int(np.ceil(my / cfg_a1.area_segura_x_mm)))
        div_z = max(1, int(np.ceil(mz / cfg_a1.area_segura_y_mm)))
        # Espessura teórica de uma parede real de 15 cm (150 mm) nessa escala
        parede_15cm_mm = 150.0 / esc
        tabela.append(
            {
                "escala": f"1:{esc}",
                "largura_cm": round(mx / 10.0, 1),
                "profundidade_cm": round(my / 10.0, 1),
                "altura_cm": round(mz / 10.0, 1),
                "divisoes_fachada_x_y_z": f"{div_x} x {div_y} (alt: {div_z})",
                "parede_15cm_vira_mm": round(parede_15cm_mm, 2),
                "precisa_engrossar_parede": parede_15cm_mm < 2.0,
            }
        )
    return tabela


# Explicação simples da função acima:
# Faz uma conta rápida mostrando que tamanho a maquete vai ficar (em centímetros)
# nas escalas 1:25, 1:50, 1:75, 1:100, 1:150 e 1:200, e avisa se as paredes
# ficariam finas demais (abaixo de 2 mm) precisando do nosso reforço automático.


def salvar_preview_diagnostico(pontos_por_tipo: dict, caminho_png: Path, titulo: str) -> None:
    """Salva uma imagem PNG com 3 vistas rápidas do IFC (Planta de cima, Frente X-Z e Lateral Y-Z)."""
    fig, eixos = plt.subplots(1, 3, figsize=(15, 5), dpi=140)
    cores = {
        "lajes_telhado": ("#94a3b8", 1.5, 0.35, "Lajes / Telhado"),
        "paredes": ("#1e3a8a", 2.0, 0.55, "Paredes"),
        "janelas_portas": ("#f59e0b", 3.5, 0.85, "Janelas / Portas"),
        "outros": ("#10b981", 1.5, 0.40, "Outros (pilares, escadas, etc.)"),
    }

    vistas = [
        (0, 0, 1, "Vista de Cima (Planta X × Y)", "X (m)", "Y (m)"),
        (1, 0, 2, "Vista Frontal (X × Altura Z)", "X (m)", "Altura Z (m)"),
        (2, 1, 2, "Vista Lateral (Y × Altura Z)", "Y (m)", "Altura Z (m)"),
    ]

    for idx_ax, c1, c2, subtitulo, lab1, lab2 in vistas:
        ax = eixos[idx_ax]
        ax.set_facecolor("#f8fafc")
        for chave, (cor, tam, alfa, rotulo) in cores.items():
            listas = pontos_por_tipo.get(chave, [])
            if not listas:
                continue
            pts = np.vstack(listas)
            # Limita a 25.000 pontos por grupo para manter o desenho leve
            if len(pts) > 25000:
                passo = len(pts) // 25000
                pts = pts[::passo]
            ax.scatter(pts[:, c1], pts[:, c2], s=tam, c=cor, alpha=alfa, label=rotulo, edgecolors="none")

        ax.set_title(subtitulo, fontsize=10, fontweight="bold")
        ax.set_xlabel(lab1)
        ax.set_ylabel(lab2)
        ax.set_aspect("equal", adjustable="datalim")
        ax.grid(True, linestyle=":", alpha=0.5)
        if idx_ax == 0:
            ax.legend(loc="best", fontsize=7.5, markerscale=2.5)

    fig.suptitle(f"Raio-X do IFC — {titulo}", fontsize=12, fontweight="bold")
    plt.tight_layout()
    plt.savefig(caminho_png)
    plt.close(fig)


# Explicação simples da função acima:
# Desenha 3 "fotografias" simplificadas do prédio (de cima, de frente e de lado)
# separando paredes em azul, janelas/portas em amarelo e lajes em cinza, para
# visualizarmos o formato real do arquivo antes de cortar qualquer coisa.


def diagnosticar_ifc(caminho_ifc: Path, pasta_saida: Path | None = None) -> dict:
    """
    Executa o diagnóstico completo de um arquivo .ifc e salva tanto um resumo
    em JSON quanto uma imagem PNG com as 3 vistas do modelo.
    """
    caminho_ifc = Path(caminho_ifc)
    if not caminho_ifc.exists():
        raise FileNotFoundError(f"Arquivo IFC não encontrado: {caminho_ifc}")

    if pasta_saida is None:
        pasta_saida = PASTA_SAIDA / caminho_ifc.stem
    pasta_saida.mkdir(parents=True, exist_ok=True)

    modelo = ifcopenshell.open(str(caminho_ifc))

    # Informações gerais do projeto e software que gerou o IFC
    projetos = modelo.by_type("IfcProject")
    nome_projeto = projetos[0].Name if projetos and projetos[0].Name else caminho_ifc.stem
    apps = modelo.by_type("IfcApplication")
    software_origem = apps[0].ApplicationFullName if apps else "Desconhecido"

    # Contagem de todos os tipos de elementos físicos presentes no arquivo
    contagem_classes = Counter()
    for elem in modelo.by_type("IfcProduct"):
        contagem_classes[elem.is_a()] += 1

    # Diagnóstico do campo IsExternal nas paredes, janelas e portas
    status_external = {}
    for tipo_check in ("IfcWall", "IfcWindow", "IfcDoor", "IfcSlab", "IfcRoof"):
        itens = modelo.by_type(tipo_check)
        if itens:
            c = Counter(verificar_is_external(el) for el in itens)
            status_external[tipo_check] = dict(c)

    # Pavimentos
    pavimentos = coletar_pavimentos(modelo)

    # Geometria e dimensões reais em metros
    geo = calcular_geometria_e_dimensoes(modelo)

    # Tabela de escalas (usando o núcleo do prédio para não distorcer com objetos perdidos)
    dim_ref = geo.get("dimensoes_nucleo_m") or geo.get("dimensoes_m")
    escalas = simular_escalas(dim_ref) if dim_ref else []

    # Gera pré-visualização PNG
    caminho_preview = pasta_saida / "diagnostico_visual.png"
    if geo["total_geometrias_validas"] > 0:
        salvar_preview_diagnostico(geo["pontos_por_tipo"], caminho_preview, caminho_ifc.name)

    relatorio = {
        "arquivo": caminho_ifc.name,
        "tamanho_mb": round(caminho_ifc.stat().st_size / (1024 * 1024), 2),
        "esquema_ifc": modelo.schema,
        "nome_projeto": nome_projeto,
        "software_origem": software_origem,
        "pavimentos": pavimentos,
        "contagem_elementos": dict(contagem_classes.most_common(25)),
        "diagnostico_is_external": status_external,
        "total_geometrias_validas": geo["total_geometrias_validas"],
        "falhas_geometria": geo["falhas_geometria"],
        "dimensoes_totais_m": geo["dimensoes_m"],
        "dimensoes_nucleo_m": geo.get("dimensoes_nucleo_m"),
        "simulacao_escalas": escalas,
        "preview_png": str(caminho_preview) if caminho_preview.exists() else None,
    }

    caminho_json = pasta_saida / "diagnostico_ifc.json"
    caminho_json.write_text(json.dumps(relatorio, indent=2, ensure_ascii=False), encoding="utf-8")
    relatorio["arquivo_json"] = str(caminho_json)
    return relatorio


# Explicação simples da função acima:
# É o "maestro" deste arquivo: junta todas as análises (andares, peças,
# medidas reais, escalas e imagens), salva tudo organizadinho em JSON e PNG
# na pasta 'saida' e devolve o resultado completo.


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python -m src.leitor_ifc <caminho_do_arquivo.ifc> [pasta_saida]")
        sys.exit(1)

    ifc_path = Path(sys.argv[1])
    out_path = Path(sys.argv[2]) if len(sys.argv) >= 3 else None
    res = diagnosticar_ifc(ifc_path, out_path)
    print(json.dumps(res, indent=2, ensure_ascii=False))
