"""
================================================================================
ARQUIVO: src/visualizador.py
PARA QUE SERVE:
    Antes de você gastar 1 grama de filamento na impressora — e também para
    você apresentar o projeto de forma profissional para o cliente aprovar a
    compra — este arquivo gera imagens em alta resolução diretamente das peças
    3D reais do prédio:

    1) preview_mesas_a1.png: Mapa colorido de TODAS as mesas da Bambu Lab A1
       (256 x 256 mm) mostrando onde cada peça vai ser impressa.
    2) preview_3d_montada.png: Render 3D comparativo DIA vs. NOITE (com o
       efeito do LED quente iluminando as janelas com acetato fosco!).
    3) preview_vista_explodida.png: Vista explodida em camadas do Sistema
       Híbrido (Base Técnica -> Fachadas Térreo -> Anel + Torre LED ->
       2º Pavimento -> Tampa Removível), perfeita para explicar ao cliente
       por que a maquete fica firme, leve e com manutenção fácil do LED.
    4) preview_catalogo_pecas.png: Prancha completa mostrando a geometria REAL
       (janelas vazadas, dentes rabo-de-andorinha, pinos e furos do LED) de
       TODAS as peças que serão impressas!
================================================================================
"""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.collections import PolyCollection
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np

from src.config import ConfigImpressoraA1, obter_configuracao_padrao
from src.engenharia_maquete import PecaPronta
from src.extrator_envoltoria import EnvoltoriaExtraida
from src.montador_bambu import MesaBambu, manifold_para_trimesh


CORES_CATEGORIA = {
    "fachada": ("#bfdbfe", "#1d4ed8", "Chapa de Fachada"),
    "anel": ("#bbf7d0", "#15803d", "Anel Estrutural / LED"),
    "base": ("#fde68a", "#b45309", "Base Técnica (Fio LED)"),
    "cobertura": ("#e9d5ff", "#7e22ce", "Cobertura / Tampa Removível"),
    "led": ("#fed7aa", "#c2410c", "Torre Central de LED"),
}


def gerar_preview_mesas_a1(
    mesas: list[MesaBambu],
    caminho_png: Path,
    cfg_a1: ConfigImpressoraA1 | None = None,
) -> Path:
    """Desenha todas as mesas da Bambu Lab A1 (256 x 256 mm) lado a lado em uma única imagem PNG."""
    if cfg_a1 is None:
        cfg_a1, _ = obter_configuracao_padrao()

    qtd = len(mesas)
    if qtd == 0:
        return caminho_png

    colunas = min(3, qtd)
    linhas = int(math.ceil(qtd / colunas))
    fig, eixos = plt.subplots(linhas, colunas, figsize=(5.4 * colunas, 5.4 * linhas), dpi=140)
    if qtd == 1:
        eixos_flat = [eixos]
    else:
        eixos_flat = list(eixos.flat)

    margem = (cfg_a1.mesa_x_mm - cfg_a1.area_segura_x_mm) / 2.0

    for idx, mesa in enumerate(mesas):
        ax = eixos_flat[idx]
        ax.set_facecolor("#f8fafc")

        # Contorno total da mesa Bambu Lab A1 (256 x 256 mm)
        ax.add_patch(patches.Rectangle((0, 0), cfg_a1.mesa_x_mm, cfg_a1.mesa_y_mm,
                                       facecolor="#ffffff", edgecolor="#334155", linewidth=2.0))
        # Área segura (240 x 240 mm) tracejada
        ax.add_patch(patches.Rectangle((margem, margem), cfg_a1.area_segura_x_mm, cfg_a1.area_segura_y_mm,
                                       facecolor="none", edgecolor="#94a3b8", linewidth=1.0, linestyle="--"))

        for it in mesa.itens:
            cor_fundo, cor_borda, _ = CORES_CATEGORIA.get(it.peca.categoria, ("#e2e8f0", "#334155", "Peça"))
            ax.add_patch(
                patches.Rectangle(
                    (it.x_mm, it.y_mm),
                    it.largura_mm,
                    it.profundidade_mm,
                    facecolor=cor_fundo,
                    edgecolor=cor_borda,
                    linewidth=1.5,
                    alpha=0.88,
                )
            )
            cx = it.x_mm + it.largura_mm / 2.0
            cy = it.y_mm + it.profundidade_mm / 2.0
            rot_txt = 90 if (it.profundidade_mm > it.largura_mm * 1.4) else 0
            tam_fonte = 6.5 if min(it.largura_mm, it.profundidade_mm) >= 16 else 5.2
            suf_ams = "*" if it.peca.solido_ams is not None else ""
            ax.text(cx, cy, f"{it.peca.codigo}{suf_ams}", ha="center", va="center",
                    fontsize=tam_fonte, fontweight="bold", color=cor_borda, rotation=rot_txt)

        tag_cor = "AMS 2 cores" if mesa.usa_ams else "1 cor"
        ax.set_title(f"Mesa {mesa.numero:02d} ({tag_cor}) — {len(mesa.itens)} peças", fontsize=10, fontweight="bold")
        ax.set_xlim(-8, cfg_a1.mesa_x_mm + 8)
        ax.set_ylim(-8, cfg_a1.mesa_y_mm + 8)
        ax.set_aspect("equal")
        ax.set_xlabel("X (mm)")
        ax.set_ylabel("Y (mm)")
        ax.grid(True, linestyle=":", alpha=0.4)

    for j in range(qtd, len(eixos_flat)):
        eixos_flat[j].axis("off")

    handles = [
        patches.Patch(facecolor=cf, edgecolor=cb, label=rot)
        for cf, cb, rot in CORES_CATEGORIA.values()
    ]
    fig.suptitle("Layout Automático nas Mesas da Bambu Lab A1 (256 × 256 mm | * = esquadria AMS)",
                 fontsize=13, fontweight="bold", y=0.992)
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.968),
               ncol=min(5, len(handles)), fontsize=9, frameon=True)

    plt.tight_layout(rect=[0, 0, 1, 0.935])
    plt.savefig(caminho_png)
    plt.close(fig)
    return caminho_png


# Explicação simples da função acima:
# Desenha cada bandeja da sua Bambu A1 em uma imagem colorida mostrando como as
# peças foram arrumadas e garantindo visualmente que nada passa da borda.


def _coletar_geometria_3d_maquete(envoltoria: EnvoltoriaExtraida, fator_cm: float, deslocamento_z_por_vol: float = 0.0):
    """Monta as listas de faces 3D (paredes, janelas e tetos) para os renders isométricos."""
    paredes_por_vol = []
    janelas_por_vol = []
    tetos_por_vol = []

    for idx_v, vol in enumerate(envoltoria.volumes):
        z_extra = idx_v * deslocamento_z_por_vol
        paredes = []
        janelas = []

        pts_teto = [(x * fator_cm, y * fator_cm, vol.z_topo_m * fator_cm + z_extra) for x, y in vol.poligono_externo_xy]
        tetos_por_vol.append(pts_teto)

        for f in vol.fachadas:
            x0, y0 = f.ponto_inicio_xy[0] * fator_cm, f.ponto_inicio_xy[1] * fator_cm
            x1, y1 = f.ponto_fim_xy[0] * fator_cm, f.ponto_fim_xy[1] * fator_cm
            z0, z1 = f.z_base_m * fator_cm + z_extra, f.z_topo_m * fator_cm + z_extra

            paredes.append([(x0, y0, z0), (x1, y1, z0), (x1, y1, z1), (x0, y0, z1)])

            if f.comprimento_m > 0.01:
                dx = (f.ponto_fim_xy[0] - f.ponto_inicio_xy[0]) / f.comprimento_m
                dy = (f.ponto_fim_xy[1] - f.ponto_inicio_xy[1]) / f.comprimento_m
                nx, ny = f.normal_externa_xy
                off = 0.16
                for ab in f.aberturas:
                    ax0 = (f.ponto_inicio_xy[0] + dx * ab.u_inicio_m) * fator_cm + nx * off
                    ay0 = (f.ponto_inicio_xy[1] + dy * ab.u_inicio_m) * fator_cm + ny * off
                    ax1 = (f.ponto_inicio_xy[0] + dx * ab.u_fim_m) * fator_cm + nx * off
                    ay1 = (f.ponto_inicio_xy[1] + dy * ab.u_fim_m) * fator_cm + ny * off
                    az0 = (f.z_base_m + ab.v_base_m) * fator_cm + z_extra
                    az1 = (f.z_base_m + ab.v_topo_m) * fator_cm + z_extra
                    janelas.append([(ax0, ay0, az0), (ax1, ay1, az0), (ax1, ay1, az1), (ax0, ay0, az1)])

        paredes_por_vol.append(paredes)
        janelas_por_vol.append(janelas)

    return paredes_por_vol, janelas_por_vol, tetos_por_vol


# Explicação simples da função acima:
# Organiza as coordenadas 3D das paredes, janelas e telhados da maquete para
# podermos desenhar tanto a maquete montada quanto a vista explodida em camadas.


def gerar_preview_3d_montada(
    envoltoria: EnvoltoriaExtraida,
    escala_denominador: float,
    caminho_png: Path,
) -> Path:
    """
    Gera um painel profissional lado a lado (estúdio DIA vs. efeito NOITE com LED)
    diretamente da geometria 3D real extraída do IFC do cliente.
    """
    fator_cm = 100.0 / escala_denominador
    paredes_v, janelas_v, tetos_v = _coletar_geometria_3d_maquete(envoltoria, fator_cm)

    lx = envoltoria.largura_x_m * fator_cm
    ly = envoltoria.profundidade_y_m * fator_cm
    lz = envoltoria.altura_z_m * fator_cm

    fig = plt.figure(figsize=(16, 6.8), dpi=160)
    fig.patch.set_facecolor("#0f172a")

    estilos = [
        {
            "pos": 121,
            "titulo": "MODO DIA — Acabamento Arquitetônico (PLA + Esquadrias AMS)",
            "bg": "#f1f5f9",
            "txt": "#0f172a",
            "parede": "#ffffff",
            "borda_p": "#64748b",
            "teto": "#e2e8f0",
            "janela": "#334155",
            "borda_j": "#0f172a",
            "base": "#cbd5e1",
            "azim": -58,
        },
        {
            "pos": 122,
            "titulo": "MODO NOITE — Iluminação Interna em LED + Acetato Fosco",
            "bg": "#0b1120",
            "txt": "#f8fafc",
            "parede": "#1e293b",
            "borda_p": "#475569",
            "teto": "#0f172a",
            "janela": "#fde047",
            "borda_j": "#f59e0b",
            "base": "#1e293b",
            "azim": -58,
        },
    ]

    # Direção aproximada da câmera (azim=-58°, elev=25°) para desenhar só janelas voltadas para quem olha
    azim_rad = math.radians(-58.0)
    cam_xy = (math.cos(azim_rad), math.sin(azim_rad))

    # Filtra janelas voltadas para a câmera e separa janelas visíveis com destaque frontal
    janelas_visiveis = []
    for vol in envoltoria.volumes:
        for f in vol.fachadas:
            nx, ny = f.normal_externa_xy
            # Produto escalar positivo indica que a fachada está virada para a câmera!
            if (nx * cam_xy[0] + ny * cam_xy[1]) <= -0.05:
                continue
            if f.comprimento_m > 0.01:
                dx = (f.ponto_fim_xy[0] - f.ponto_inicio_xy[0]) / f.comprimento_m
                dy = (f.ponto_fim_xy[1] - f.ponto_inicio_xy[1]) / f.comprimento_m
                off = 0.25
                for ab in f.aberturas:
                    ax0 = (f.ponto_inicio_xy[0] + dx * ab.u_inicio_m) * fator_cm + nx * off
                    ay0 = (f.ponto_inicio_xy[1] + dy * ab.u_inicio_m) * fator_cm + ny * off
                    ax1 = (f.ponto_inicio_xy[0] + dx * ab.u_fim_m) * fator_cm + nx * off
                    ay1 = (f.ponto_inicio_xy[1] + dy * ab.u_fim_m) * fator_cm + ny * off
                    az0 = (f.z_base_m + ab.v_base_m) * fator_cm
                    az1 = (f.z_base_m + ab.v_topo_m) * fator_cm
                    janelas_visiveis.append([(ax0, ay0, az0), (ax1, ay1, az0), (ax1, ay1, az1), (ax0, ay0, az1)])

    for est in estilos:
        ax = fig.add_subplot(est["pos"], projection="3d", computed_zorder=False)
        ax.set_facecolor(est["bg"])

        if envoltoria.volumes:
            pts_b = [(x * fator_cm, y * fator_cm, -0.8) for x, y in envoltoria.volumes[0].poligono_externo_xy]
            c_base = Poly3DCollection([pts_b], facecolors=est["base"], edgecolors=est["borda_p"], linewidths=0.8, alpha=1.0, zorder=1)
            ax.add_collection3d(c_base)

        todas_p = [f for lista in paredes_v for f in lista]
        if todas_p:
            c_par = Poly3DCollection(todas_p, facecolors=est["parede"], edgecolors=est["borda_p"], linewidths=0.7, alpha=1.0, zorder=10)
            ax.add_collection3d(c_par)
        if tetos_v:
            c_tet = Poly3DCollection(tetos_v, facecolors=est["teto"], edgecolors=est["borda_p"], linewidths=0.8, alpha=1.0, zorder=20)
            ax.add_collection3d(c_tet)

        if janelas_visiveis:
            c_jan = Poly3DCollection(janelas_visiveis, facecolors=est["janela"], edgecolors=est["borda_j"], linewidths=0.95, alpha=1.0, zorder=100)
            ax.add_collection3d(c_jan)

        z_lim = max(lz * 1.85, lx * 0.25)
        ax.set_xlim(-2, lx + 2)
        ax.set_ylim(-2, ly + 2)
        ax.set_zlim(-1.2, z_lim)
        ax.set_box_aspect((lx + 4, ly + 4, z_lim + 1.2))
        ax.view_init(elev=25, azim=est["azim"])
        ax.set_axis_off()
        ax.set_title(est["titulo"], fontsize=10.5, fontweight="bold", color="#f8fafc", pad=10)

    fig.suptitle(
        f"Maquete Arquitetônica 3D (Geometria Real do IFC) — Escala 1:{escala_denominador:g}  |  {lx:.1f} × {ly:.1f} × {lz:.1f} cm",
        fontsize=13,
        fontweight="bold",
        color="#f8fafc",
        y=0.97,
    )
    plt.tight_layout(rect=[0.01, 0.01, 0.99, 0.93])
    plt.savefig(caminho_png, facecolor=fig.get_facecolor())
    plt.close(fig)
    return caminho_png


# Explicação simples da função acima:
# Cria uma apresentação visual "Dia vs. Noite" usando a geometria real do IFC do
# cliente, mostrando como a maquete fica elegante de dia e impressionante à noite com o LED aceso!


def gerar_vista_explodida_3d(
    envoltoria: EnvoltoriaExtraida,
    escala_denominador: float,
    caminho_png: Path,
) -> Path:
    """
    Gera uma Vista Explodida 3D em camadas reais do Sistema Híbrido para explicar
    visualmente ao cliente como a maquete é montada por dentro (base de fio LED,
    fachadas deitadas com acetato, anel estrutural + torre de LED e tampa removível).
    """
    fator_cm = 100.0 / escala_denominador
    lx = envoltoria.largura_x_m * fator_cm
    ly = envoltoria.profundidade_y_m * fator_cm
    lz = envoltoria.altura_z_m * fator_cm

    fig = plt.figure(figsize=(14, 8.5), dpi=160)
    fig.patch.set_facecolor("#ffffff")
    ax = fig.add_subplot(111, projection="3d")
    ax.set_facecolor("#f8fafc")

    gap = max(5.8, lz * 0.85)
    x_txt = lx + 9.0

    # 1. BASE TÉCNICA (z = 0)
    if envoltoria.volumes:
        pts_v1 = envoltoria.volumes[0].poligono_externo_xy
        base_poly = [(x * fator_cm, y * fator_cm, 0.0) for x, y in pts_v1]
        ax.add_collection3d(Poly3DCollection([base_poly], facecolors="#fde68a", edgecolors="#b45309", linewidths=1.2, alpha=0.95))
        ax.plot([lx, x_txt - 1.0], [ly * 0.3, ly * 0.3], [0.2, 0.2], color="#b45309", linewidth=1.0, linestyle=":")
        ax.text(x_txt, ly * 0.3, 0.2, "1. BASE TÉCNICA OCA\n(canaleta de alinhamento +\npassagem escondida p/ fio LED)",
                fontsize=8.5, fontweight="bold", color="#92400e", va="center")

    # 2. FACHADAS DO VOLUME 1 (z = gap) + JANELAS COM ACETATO
    paredes_v, janelas_v, _ = _coletar_geometria_3d_maquete(envoltoria, fator_cm)
    z_v1 = gap
    if paredes_v:
        p1 = [[(x, y, z + z_v1) for (x, y, z) in face] for face in paredes_v[0]]
        ax.add_collection3d(Poly3DCollection(p1, facecolors="#dbeafe", edgecolors="#1d4ed8", linewidths=0.8, alpha=0.88))
        j1 = [[(x, y, z + z_v1) for (x, y, z) in face] for face in janelas_v[0]]
        if j1:
            ax.add_collection3d(Poly3DCollection(j1, facecolors="#facc15", edgecolors="#854d0e", linewidths=0.8, alpha=1.0))
        ax.plot([lx, x_txt - 1.0], [ly * 0.3, ly * 0.3], [z_v1 + 2.0, z_v1 + 2.0], color="#1d4ed8", linewidth=1.0, linestyle=":")
        ax.text(x_txt, ly * 0.3, z_v1 + 2.0, "2. CHAPAS DE FACHADA (TÉRREO)\n(impressas deitadas sem suporte +\nrebaixo traseiro p/ acetato fosco)",
                fontsize=8.5, fontweight="bold", color="#1e40af", va="center")

    # 3. ANEL ESTRUTURAL INTERNO + TORRE CENTRAL DE LED
    alt_v1 = (envoltoria.volumes[0].z_topo_m - envoltoria.volumes[0].z_base_m) * fator_cm if envoltoria.volumes else 4.0
    z_anel = z_v1 + alt_v1 + gap * 0.9
    if envoltoria.volumes:
        anel_poly = [(x * fator_cm, y * fator_cm, z_anel) for x, y in envoltoria.volumes[0].poligono_externo_xy]
        ax.add_collection3d(Poly3DCollection([anel_poly], facecolors="#bbf7d0", edgecolors="#15803d", linewidths=1.3, alpha=0.75))
        cx, cy = lx * 0.52, ly * 0.55
        theta = np.linspace(0, 2 * np.pi, 20)
        r_led = 1.2
        z_torre_topo = z_anel + max(4.2, lz * 0.6)
        for k in range(len(theta) - 1):
            t0, t1 = theta[k], theta[k + 1]
            face_cil = [
                (cx + r_led * np.cos(t0), cy + r_led * np.sin(t0), z_anel),
                (cx + r_led * np.cos(t1), cy + r_led * np.sin(t1), z_anel),
                (cx + r_led * np.cos(t1), cy + r_led * np.sin(t1), z_torre_topo),
                (cx + r_led * np.cos(t0), cy + r_led * np.sin(t0), z_torre_topo),
            ]
            ax.add_collection3d(Poly3DCollection([face_cil], facecolors="#fb923c", edgecolors="#c2410c", linewidths=0.4, alpha=0.95))
        ax.plot([lx, x_txt - 1.0], [ly * 0.3, ly * 0.3], [z_anel + 0.5, z_anel + 0.5], color="#15803d", linewidth=1.0, linestyle=":")
        ax.text(x_txt, ly * 0.3, z_anel + 0.5, "3. ANEL ESTRUTURAL + TORRE LED\n(miolo 100% oco = economia de PLA +\nLED em espiral iluminando 360°)",
                fontsize=8.5, fontweight="bold", color="#166534", va="center")

    # 4. PAVIMENTO SUPERIOR (se existir)
    z_atual = z_anel + gap * 1.15
    if len(envoltoria.volumes) >= 2:
        p2 = [[(x, y, (z - envoltoria.volumes[1].z_base_m * fator_cm) + z_atual) for (x, y, z) in face] for face in paredes_v[1]]
        ax.add_collection3d(Poly3DCollection(p2, facecolors="#bfdbfe", edgecolors="#1e40af", linewidths=0.85, alpha=0.90))
        j2 = [[(x, y, (z - envoltoria.volumes[1].z_base_m * fator_cm) + z_atual) for (x, y, z) in face] for face in janelas_v[1]]
        if j2:
            ax.add_collection3d(Poly3DCollection(j2, facecolors="#facc15", edgecolors="#854d0e", linewidths=0.8, alpha=1.0))
        ax.plot([lx * 0.92, x_txt - 1.0], [ly * 0.35, ly * 0.3], [z_atual + 1.0, z_atual + 1.0], color="#1e3a8a", linewidth=1.0, linestyle=":")
        ax.text(x_txt, ly * 0.3, z_atual + 1.0, "4. PAVIMENTO SUPERIOR\n(encaixado sobre cobertura vazada\npara a luz do LED subir livre)",
                fontsize=8.5, fontweight="bold", color="#1e3a8a", va="center")
        alt_v2 = (envoltoria.volumes[1].z_topo_m - envoltoria.volumes[1].z_base_m) * fator_cm
        z_tampa = z_atual + alt_v2 + gap * 0.95
    else:
        z_tampa = z_atual + 2.0

    # 5. TAMPA SUPERIOR REMOVÍVEL
    if envoltoria.volumes:
        ultimo_vol = envoltoria.volumes[-1]
        tampa_poly = [(x * fator_cm, y * fator_cm, z_tampa) for x, y in ultimo_vol.poligono_externo_xy]
        ax.add_collection3d(Poly3DCollection([tampa_poly], facecolors="#e9d5ff", edgecolors="#7e22ce", linewidths=1.4, alpha=0.92))
        ax.plot([lx * 0.92, x_txt - 1.0], [ly * 0.35, ly * 0.3], [z_tampa, z_tampa], color="#7e22ce", linewidth=1.0, linestyle=":")
        ax.text(x_txt, ly * 0.3, z_tampa, "5. TAMPA SUPERIOR REMOVÍVEL\n(encaixe c/ batente sem cola —\nabre por cima p/ manutenção do LED)",
                fontsize=8.5, fontweight="bold", color="#6b21a8", va="center")

    for gx, gy in [(lx * 0.25, ly * 0.2), (lx * 0.78, ly * 0.2), (lx * 0.78, ly * 0.85)]:
        ax.plot([gx, gx], [gy, gy], [0, z_tampa], color="#94a3b8", linestyle="--", linewidth=0.8, alpha=0.6)

    z_max_plot = z_tampa + 4.5
    ax.set_xlim(-2, lx + 36)
    ax.set_ylim(-2, ly + 4)
    ax.set_zlim(-1, z_max_plot)
    ax.set_box_aspect((lx + 38, ly + 6, z_max_plot + 1))
    ax.view_init(elev=22, azim=-56)
    ax.set_axis_off()
    ax.set_title(
        "Engenharia Híbrida em Vista Explodida — Como a Maquete é Construída por Dentro",
        fontsize=13,
        fontweight="bold",
        color="#0f172a",
        pad=6,
    )

    plt.tight_layout()
    plt.savefig(caminho_png, facecolor="#ffffff")
    plt.close(fig)
    return caminho_png


# Explicação simples da função acima:
# Desenha a maquete "aberta em andares flutuando" (vista explodida) com setas e
# explicações para o cliente entender na hora toda a engenharia inteligente por dentro!


def _desenhar_silhueta_real_peca(ax, peca: PecaPronta, cor_base: str, cor_borda: str) -> None:
    """
    Desenha a geometria REAL (triângulos vistos de cima, mostrando janelas vazadas,
    dentes rabo-de-andorinha, pinos e furos do LED!) de uma PecaPronta.
    """
    malha = manifold_para_trimesh(peca.solido_base)
    verts = malha.vertices
    faces = malha.faces
    normais = malha.face_normals

    mask_topo = normais[:, 2] > 0.5
    if not np.any(mask_topo):
        mask_topo = np.ones(len(faces), dtype=bool)

    tris_xy = verts[faces[mask_topo]][:, :, :2]
    col = PolyCollection(tris_xy, facecolors=cor_base, edgecolors="none", antialiaseds=False)
    ax.add_collection(col)

    mask_lat = np.abs(normais[:, 2]) < 0.25
    if np.any(mask_lat):
        lat_verts = verts[faces[mask_lat]][:, :, :2]
        col_borda = PolyCollection(lat_verts, facecolors="none", edgecolors=cor_borda, linewidths=0.45, alpha=0.85)
        ax.add_collection(col_borda)

    if peca.solido_ams is not None and not peca.solido_ams.is_empty():
        malha_ams = manifold_para_trimesh(peca.solido_ams)
        v_a = malha_ams.vertices
        f_a = malha_ams.faces
        n_a = malha_ams.face_normals
        m_a = n_a[:, 2] > 0.5
        if np.any(m_a):
            tris_ams = v_a[f_a[m_a]][:, :, :2]
            ax.add_collection(PolyCollection(tris_ams, facecolors="#1e293b", edgecolors="#0f172a", linewidths=0.35))


# Explicação simples da função acima:
# Pega o arquivo 3D verdadeiro de uma peça e "fotografa" ela exatamente de cima,
# mostrando todos os buracos de janela, os dentes de encaixe e as esquadrias AMS!


def gerar_catalogo_todas_pecas(pecas: list[PecaPronta], caminho_png: Path) -> Path:
    """
    Gera uma prancha de catálogo visual em alta resolução exibindo a geometria
    REAL de TODAS as peças da maquete (com código, tamanho em mm e destaque AMS).
    """
    if not pecas:
        return caminho_png

    ordem_cat = {"fachada": 0, "base": 1, "anel": 2, "cobertura": 3, "led": 4}
    ordenadas = sorted(pecas, key=lambda p: (ordem_cat.get(p.categoria, 9), 0 if p.solido_ams else 1, p.codigo))

    qtd = len(ordenadas)
    colunas = 6
    linhas = int(math.ceil(qtd / colunas))
    fig, eixos = plt.subplots(linhas, colunas, figsize=(3.2 * colunas, 2.75 * linhas), dpi=140)
    fig.patch.set_facecolor("#ffffff")
    eixos_flat = list(eixos.flat) if qtd > 1 else [eixos]

    for idx, peca in enumerate(ordenadas):
        ax = eixos_flat[idx]
        ax.set_facecolor("#f8fafc")
        cor_fundo, cor_borda, _ = CORES_CATEGORIA.get(peca.categoria, ("#cbd5e1", "#334155", "Peça"))

        _desenhar_silhueta_real_peca(ax, peca, cor_fundo, cor_borda)

        lx, ly, lz = peca.dimensoes_mm
        pad = max(lx, ly) * 0.12 + 2.0
        ax.set_xlim(-pad, lx + pad)
        ax.set_ylim(-pad, ly + pad)
        ax.set_aspect("equal", adjustable="box")
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_edgecolor("#cbd5e1")
            spine.set_linewidth(0.9)

        badge_ams = " [AMS]" if peca.solido_ams is not None else ""
        ax.set_title(
            f"{peca.codigo}{badge_ams}\n{lx:.0f} × {ly:.0f} × {lz:.1f} mm",
            fontsize=8.2,
            fontweight="bold",
            color=cor_borda,
            pad=4,
        )

    for j in range(qtd, len(eixos_flat)):
        eixos_flat[j].axis("off")

    handles = [
        patches.Patch(facecolor=cf, edgecolor=cb, label=rot)
        for cf, cb, rot in CORES_CATEGORIA.values()
    ]
    handles.append(patches.Patch(facecolor="#1e293b", edgecolor="#0f172a", label="Esquadrias AMS (2ª cor)"))

    fig.suptitle(
        f"Catálogo Real de Todas as {qtd} Peças da Maquete (Geometria 3D Real — Prontas para Bambu Lab A1)",
        fontsize=15,
        fontweight="bold",
        color="#0f172a",
        y=0.992,
    )
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.968),
               ncol=6, fontsize=9.5, frameon=True)

    plt.tight_layout(rect=[0.005, 0.005, 0.995, 0.945])
    plt.savefig(caminho_png, facecolor="#ffffff")
    plt.close(fig)
    return caminho_png


# Explicação simples da função acima:
# Monta um grande "catálogo de vitrine" com a foto real de cima de TODAS as peças
# (por exemplo, todas as 52 peças do Madalosso) para o cliente ver cada janela,
# cada encaixe e o nível profissional do trabalho antes mesmo de imprimir!
