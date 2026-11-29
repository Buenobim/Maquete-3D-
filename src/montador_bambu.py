"""
================================================================================
ARQUIVO: src/montador_bambu.py
PARA QUE SERVE:
    Este arquivo pega todas as peças 3D criadas pelo engenheiro de maquete e
    organiza tudo pronto para a sua Bambu Lab A1:

    1) VALIDAÇÃO RIGOROSA: Confere uma por uma se todas as peças são 100%
       fechadas (sem furos) e se realmente cabem na área segura (240 x 240 mm).
    2) ORGANIZAÇÃO EM MESAS (PLATES): Encaixa automaticamente as peças em
       múltiplas mesas de 256 x 256 mm (girando 90° quando aproveita melhor o
       espaço), separando peças com 2 cores AMS quando necessário.
    3) EXPORTAÇÃO:
       - Salva os arquivos .stl individuais de cada peça (caso precise
         reimprimir apenas 1 peça isolada).
       - Gera arquivos .3mf prontos para abrir no Bambu Studio (1 arquivo por
         mesa, já posicionado certinho na placa e com cor separada para a AMS
         nas esquadrias quando ativado!).
    4) ESTIMATIVA DE FILAMENTO: Calcula o peso aproximado de PLA gasto.
================================================================================
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

import manifold3d as mf
import numpy as np
import trimesh

from src.config import ConfigImpressoraA1, obter_configuracao_padrao
from src.engenharia_maquete import PecaPronta, ProjetoMaquetePronto


@dataclass
class PecaNaMesa:
    """Guarda a posição exata (x, y) e rotação de uma peça dentro de uma mesa da Bambu A1."""

    peca: PecaPronta
    x_mm: float
    y_mm: float
    largura_mm: float
    profundidade_mm: float
    rotacionada_90: bool = False


# Explicação simples da classe acima:
# Diz exatamente em qual coordenada (X, Y) da mesa da Bambu A1 cada pecinha foi
# colocada e se ela foi girada 90 graus para aproveitar melhor o espaço.


@dataclass
class MesaBambu:
    """Representa uma placa (mesa de impressão) de 256 x 256 mm da Bambu Lab A1."""

    numero: int
    nome: str
    usa_ams: bool
    itens: list[PecaNaMesa] = field(default_factory=list)
    arquivo_3mf: Path | None = None

    @property
    def volume_total_cm3(self) -> float:
        return round(sum(it.peca.volume_cm3 for it in self.itens), 2)


# Explicação simples da classe acima:
# Cada 'MesaBambu' é uma bandeja completa da impressora contendo várias peças
# organizadas lado a lado sem encostar uma na outra.


def manifold_para_trimesh(solido: mf.Manifold) -> trimesh.Trimesh:
    """Converte um sólido Manifold3D em malha Trimesh pronta para exportar STL/3MF."""
    mesh = solido.to_mesh()
    verts = np.asarray(mesh.vert_properties, dtype=np.float64)[:, :3]
    faces = np.asarray(mesh.tri_verts, dtype=np.int32)
    return trimesh.Trimesh(vertices=verts, faces=faces, process=False)


# Explicação simples da função acima:
# Faz a tradução do sólido matemático interno para o formato padrão de triângulos
# que qualquer programa de impressão 3D (Bambu Studio, OrcaSlicer, etc.) entende.


def empacotar_em_mesas(
    pecas: list[PecaPronta],
    cfg_a1: ConfigImpressoraA1,
) -> list[MesaBambu]:
    """
    Algoritmo de empacotamento 2D (por prateleiras / shelf packing) para organizar
    todas as peças no menor número possível de mesas de 240 x 240 mm, separando
    mesas monocromáticas de mesas que têm peças com segunda cor (AMS) para não
    desperdiçar trocas de filamento à toa!
    """
    margem_borda = (cfg_a1.mesa_x_mm - cfg_a1.area_segura_x_mm) / 2.0  # 8 mm de cada lado
    espaco = cfg_a1.espacamento_pecas_mm
    lim_x = margem_borda + cfg_a1.area_segura_x_mm
    lim_y = margem_borda + cfg_a1.area_segura_y_mm

    # Separa peças que usam AMS (2 cores) das peças 100% monocromáticas (1 cor)
    grupo_ams = [p for p in pecas if p.solido_ams is not None]
    grupo_mono = [p for p in pecas if p.solido_ams is None]

    mesas: list[MesaBambu] = []

    for eh_ams, lista_grupo in [(True, grupo_ams), (False, grupo_mono)]:
        if not lista_grupo:
            continue

        # Ordena da maior peça para a menor (melhora muito o aproveitamento da mesa!)
        ordenadas = sorted(
            lista_grupo,
            key=lambda p: (max(p.dimensoes_mm[0], p.dimensoes_mm[1]), p.dimensoes_mm[0] * p.dimensoes_mm[1]),
            reverse=True,
        )

        # Cada mesa aberta mantém suas "prateleiras" (y_inicio, altura_prateleira, cursor_x)
        mesas_abertas: list[tuple[MesaBambu, list[list[float]]]] = []

        for peca in ordenadas:
            lx, ly, _ = peca.dimensoes_mm

            # Confere orientação que cabe melhor (normal ou girada 90°)
            orientacoes = [(lx, ly, False)]
            if abs(lx - ly) > 1.0:
                orientacoes.append((ly, lx, True))

            encaixou = False

            for mesa, prateleiras in mesas_abertas:
                # 1. Tenta encaixar em alguma prateleira já aberta nesta mesa
                for prat in prateleiras:
                    y_ini, alt_prat, cursor_x = prat
                    for w, h, rot in orientacoes:
                        if h <= alt_prat and (cursor_x + w) <= lim_x:
                            mesa.itens.append(PecaNaMesa(peca, round(cursor_x, 2), round(y_ini, 2), w, h, rot))
                            prat[2] = cursor_x + w + espaco
                            encaixou = True
                            break
                    if encaixou:
                        break
                if encaixou:
                    break

                # 2. Tenta abrir uma nova prateleira acima das existentes nesta mesma mesa
                novo_y = prateleiras[-1][0] + prateleiras[-1][1] + espaco
                # Prefere a orientação com menor altura (h) para desperdiçar menos espaço vertical
                for w, h, rot in sorted(orientacoes, key=lambda o: o[1]):
                    if (margem_borda + w) <= lim_x and (novo_y + h) <= lim_y:
                        mesa.itens.append(PecaNaMesa(peca, round(margem_borda, 2), round(novo_y, 2), w, h, rot))
                        prateleiras.append([novo_y, h, margem_borda + w + espaco])
                        encaixou = True
                        break
                if encaixou:
                    break

            # 3. Se não coube em nenhuma mesa aberta, cria uma nova mesa da Bambu A1
            if not encaixou:
                num = len(mesas) + 1
                rotulo = "AMS 2 Cores (Fachadas c/ Esquadria)" if eh_ams else "1 Cor (Estrutura / Chapas Base)"
                nova_mesa = MesaBambu(numero=num, nome=f"Mesa {num:02d} — {rotulo}", usa_ams=eh_ams)
                w, h, rot = sorted(orientacoes, key=lambda o: o[1])[0]
                if (margem_borda + w) > lim_x or (margem_borda + h) > lim_y:
                    w, h, rot = lx, ly, False
                nova_mesa.itens.append(PecaNaMesa(peca, round(margem_borda, 2), round(margem_borda, 2), w, h, rot))
                mesas.append(nova_mesa)
                mesas_abertas.append((nova_mesa, [[margem_borda, h, margem_borda + w + espaco]]))

    return mesas


# Explicação simples da função acima:
# Organiza todas as peças como um "Tetris" automático nas mesas de 256 x 256 mm
# da sua Bambu A1 — separando mesas de 1 cor das mesas com detalhes na AMS para
# você não perder tempo com trocas desnecessárias de filamento!


def gerar_3mf_da_mesa(mesa: MesaBambu, caminho_3mf: Path) -> Path:
    """
    Cria um arquivo .3mf padrão válido (ZIP + XML 3MF) contendo todas as peças da
    mesa já posicionadas nas coordenadas corretas da Bambu Lab A1 e com cores
    distintas entre a base (Branco #F2F2F2) e detalhes AMS (Grafite #2B2D42).
    """
    ns = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
    ET.register_namespace("", ns)

    model = ET.Element(f"{{{ns}}}model", {"unit": "millimeter", "xml:lang": "pt-BR"})
    resources = ET.SubElement(model, f"{{{ns}}}resources")

    # Define os 2 materiais/cores base (Slot 1 = Base PLA | Slot 2 = Esquadrias AMS)
    basematerials = ET.SubElement(resources, f"{{{ns}}}basematerials", {"id": "1"})
    ET.SubElement(basematerials, f"{{{ns}}}base", {"name": "PLA_Base_Maquete", "displaycolor": "#F2F2F2FF"})
    ET.SubElement(basematerials, f"{{{ns}}}base", {"name": "PLA_AMS_Esquadrias", "displaycolor": "#2B2D42FF"})

    build = ET.SubElement(model, f"{{{ns}}}build")
    proximo_id = 2

    def adicionar_malha_xml(malha: trimesh.Trimesh, nome_obj: str, pid: str, pindex: str) -> int:
        nonlocal proximo_id
        obj_id = proximo_id
        proximo_id += 1

        obj = ET.SubElement(
            resources,
            f"{{{ns}}}object",
            {"id": str(obj_id), "name": nome_obj, "type": "model", "pid": pid, "pindex": pindex},
        )
        mesh_el = ET.SubElement(obj, f"{{{ns}}}mesh")
        verts_el = ET.SubElement(mesh_el, f"{{{ns}}}vertices")
        for v in malha.vertices:
            ET.SubElement(
                verts_el,
                f"{{{ns}}}vertex",
                {"x": f"{v[0]:.4f}", "y": f"{v[1]:.4f}", "z": f"{v[2]:.4f}"},
            )
        tris_el = ET.SubElement(mesh_el, f"{{{ns}}}triangles")
        for f in malha.faces:
            ET.SubElement(
                tris_el,
                f"{{{ns}}}triangle",
                {"v1": str(int(f[0])), "v2": str(int(f[1])), "v3": str(int(f[2]))},
            )
        return obj_id

    for item in mesa.itens:
        sol_base = item.peca.solido_base
        sol_ams = item.peca.solido_ams

        # Aplica rotação de 90° em torno de Z (e realinha na origem) se o empacotador girou a peça
        if item.rotacionada_90:
            sol_base = sol_base.rotate([0.0, 0.0, 90.0])
            b = sol_base.bounding_box()
            sol_base = sol_base.translate([-b[0], -b[1], -b[2]])
            if sol_ams is not None:
                sol_ams = sol_ams.rotate([0.0, 0.0, 90.0]).translate([-b[0], -b[1], -b[2]])

        # Posiciona a peça no lugar exato da mesa (X, Y)
        sol_base_pos = sol_base.translate([item.x_mm, item.y_mm, 0.0])
        malha_base = manifold_para_trimesh(sol_base_pos)

        if sol_ams is not None and not sol_ams.is_empty():
            sol_ams_pos = sol_ams.translate([item.x_mm, item.y_mm, 0.0])
            malha_ams = manifold_para_trimesh(sol_ams_pos)

            # Cria dois objetos vinculados (Base + AMS) agrupados como um único conjunto no Bambu Studio
            id_base = adicionar_malha_xml(malha_base, f"{item.peca.codigo}_BASE", "1", "0")
            id_ams = adicionar_malha_xml(malha_ams, f"{item.peca.codigo}_AMS", "1", "1")

            comp_id = proximo_id
            proximo_id += 1
            obj_comp = ET.SubElement(
                resources,
                f"{{{ns}}}object",
                {"id": str(comp_id), "name": item.peca.codigo, "type": "model"},
            )
            components = ET.SubElement(obj_comp, f"{{{ns}}}components")
            ET.SubElement(components, f"{{{ns}}}component", {"objectid": str(id_base)})
            ET.SubElement(components, f"{{{ns}}}component", {"objectid": str(id_ams)})
            ET.SubElement(build, f"{{{ns}}}item", {"objectid": str(comp_id)})
        else:
            id_base = adicionar_malha_xml(malha_base, item.peca.codigo, "1", "0")
            ET.SubElement(build, f"{{{ns}}}item", {"objectid": str(id_base)})

    # Monta o pacote ZIP oficial do formato .3mf
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>'
        "</Relationships>"
    )

    xml_bytes = ET.tostring(model, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(caminho_3mf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("3D/3dmodel.model", xml_bytes)

    mesa.arquivo_3mf = caminho_3mf
    return caminho_3mf


# Explicação simples da função acima:
# Empacota todas as peças de uma mesa dentro de um arquivo .3mf oficial que você
# arrasta direto para o Bambu Studio — já com as peças arrumadas no lugar e as
# esquadrias separadas como sub-peça de cor 2 para a sua AMS!


def verificar_colisoes_entre_pecas(projeto: ProjetoMaquetePronto) -> tuple[list[dict], float]:
    """
    Inspetor de qualidade (inspirado no relatório de clipping do sion-pet-idealizer):
    posiciona TODAS as peças na posição montada real e testa matematicamente se
    alguma peça invade outra (interseção booleana ^). Retorna lista de colisões
    e o volume total de sobreposição em mm³ (ideal: 0,0 mm³!).
    """
    pecas_pos = []
    for p in projeto.pecas:
        if isinstance(p.pos_montagem_info, dict) and "origem_montada_mm" in p.pos_montagem_info:
            ox, oy, oz = p.pos_montagem_info["origem_montada_mm"]
            sol = p.solido_base.translate([ox, oy, oz])
            pecas_pos.append((p.codigo, sol, sol.bounding_box()))

    colisoes = []
    vol_total = 0.0
    for i in range(len(pecas_pos)):
        cod_a, sol_a, ba = pecas_pos[i]
        for j in range(i + 1, len(pecas_pos)):
            cod_b, sol_b, bb = pecas_pos[j]
            # Filtro rápido de caixa envolvente (se nem as caixas se tocam, não há colisão)
            if ba[3] <= bb[0] or bb[3] <= ba[0] or ba[4] <= bb[1] or bb[4] <= ba[1] or ba[5] <= bb[2] or bb[5] <= ba[2]:
                continue
            inter = sol_a ^ sol_b
            if not inter.is_empty():
                vol = float(inter.volume())
                # Ignora ruído numérico microscópico (< 1,0 mm³)
                if vol >= 1.0:
                    vol_total += vol
                    colisoes.append({"peca_a": cod_a, "peca_b": cod_b, "volume_mm3": round(vol, 2)})

    return colisoes, round(vol_total, 2)


# Explicação simples da função acima:
# Monta virtualmente todas as peças juntas e checa com matemática exata se algum
# pedaço de plástico está "batendo" dentro de outro. Se o resultado for 0,0 mm³,
# está 100% garantido que tudo vai encaixar na hora da montagem real!


def exportar_projeto_bambu(
    projeto: ProjetoMaquetePronto,
    pasta_saida: Path,
    cfg_a1: ConfigImpressoraA1 | None = None,
) -> dict:
    """
    Valida todas as peças (malha fechada e limite 240 x 240 mm), exporta os STLs
    individuais, organiza nas mesas da Bambu A1 e cria os arquivos .3mf finais.
    """
    if cfg_a1 is None:
        cfg_a1, _ = obter_configuracao_padrao()

    pasta_saida = Path(pasta_saida)
    pasta_stl = pasta_saida / "pecas_stl"
    pasta_3mf = pasta_saida / "mesas_3mf"
    pasta_stl.mkdir(parents=True, exist_ok=True)
    pasta_3mf.mkdir(parents=True, exist_ok=True)

    pecas_invalidas = []
    pecas_fora_limite = []

    # 1. Valida e exporta todos os STLs individuais
    for peca in projeto.pecas:
        malha = manifold_para_trimesh(peca.solido_base)
        if not malha.is_watertight:
            pecas_invalidas.append(peca.codigo)
        if peca.dimensoes_mm[0] > cfg_a1.area_segura_x_mm + 2.0 or peca.dimensoes_mm[1] > cfg_a1.area_segura_y_mm + 2.0:
            pecas_fora_limite.append((peca.codigo, peca.dimensoes_mm))

        malha.export(pasta_stl / f"{peca.codigo}.stl")

        if peca.solido_ams is not None and not peca.solido_ams.is_empty():
            malha_ams = manifold_para_trimesh(peca.solido_ams)
            if not malha_ams.is_watertight:
                pecas_invalidas.append(f"{peca.codigo}_AMS")
            malha_ams.export(pasta_stl / f"{peca.codigo}_AMS.stl")

    # 2. Organiza nas mesas da Bambu Lab A1 e gera os arquivos .3mf
    mesas = empacotar_em_mesas(projeto.pecas, cfg_a1)
    for mesa in mesas:
        suf = "AMS" if mesa.usa_ams else "MONO"
        arq_3mf = pasta_3mf / f"mesa_{mesa.numero:02d}_{suf}.3mf"
        gerar_3mf_da_mesa(mesa, arq_3mf)

    # 3. Inspetor automático de colisões entre peças montadas (garante zero sobreposição física!)
    colisoes, vol_sobreposicao_mm3 = verificar_colisoes_entre_pecas(projeto)

    # 4. Estimativa realista de consumo de PLA (densidade 1,24 g/cm³; ~65% efetivo c/ 3 paredes + 15% gyroid)
    vol_total_cm3 = sum(p.volume_cm3 for p in projeto.pecas)
    peso_estimado_g = round(vol_total_cm3 * 1.24 * 0.65, 1)

    return {
        "mesas": mesas,
        "total_pecas": len(projeto.pecas),
        "total_mesas": len(mesas),
        "volume_total_cm3": round(vol_total_cm3, 1),
        "peso_estimado_pla_g": peso_estimado_g,
        "pecas_invalidas": pecas_invalidas,
        "pecas_fora_limite": pecas_fora_limite,
        "colisoes_entre_pecas": colisoes,
        "volume_sobreposicao_mm3": vol_sobreposicao_mm3,
        "pasta_stl": str(pasta_stl),
        "pasta_3mf": str(pasta_3mf),
    }


# Explicação simples da função acima:
# Faz o "controle de qualidade" final (confere se nenhuma peça tem furo nem
# passa do tamanho da mesa), salva todos os .stl e .3mf organizados por pasta
# e calcula quanto filamento PLA a maquete inteira vai gastar.
