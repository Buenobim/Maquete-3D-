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
    "fachada": ("#e2e8f0", "#1e3a8a", "Casca Externa / Fachada"),
    "marquise": ("#bae6fd", "#0369a1", "Marquise Saliente (s/ suporte)"),
    "claraboia": ("#fef08a", "#a16207", "Claraboia de Telhado (LED)"),
    "anel": ("#bbf7d0", "#15803d", "Anel Estrutural / LED"),
    "base": ("#fde68a", "#b45309", "Base Técnica (Fio LED)"),
    "cobertura": ("#e9d5ff", "#7e22ce", "Cobertura Removível"),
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
    REAL de TODAS as peças da maquete (em vista 3D isométrica sombreada para
    peças volumétricas como a casca externa, e vista superior real p/ chapas!).
    """
    if not pecas:
        return caminho_png

    ordem_cat = {"fachada": 0, "marquise": 1, "claraboia": 2, "cobertura": 3, "base": 4, "anel": 5, "led": 6}
    ordenadas = sorted(pecas, key=lambda p: (ordem_cat.get(p.categoria, 9), 0 if p.solido_ams else 1, p.codigo))

    # Cores RGB suaves para render 3D sombreado de cada categoria no catálogo
    rgb_cat = {
        "fachada": (0.92, 0.94, 0.98),
        "marquise": (0.72, 0.90, 0.99),
        "claraboia": (0.99, 0.92, 0.48),
        "anel": (0.73, 0.95, 0.81),
        "base": (0.98, 0.88, 0.56),
        "cobertura": (0.89, 0.81, 0.98),
        "led": (0.99, 0.72, 0.48),
    }

    qtd = len(ordenadas)
    colunas = min(5, max(3, qtd))
    linhas = int(math.ceil(qtd / colunas))
    fig, eixos = plt.subplots(linhas, colunas, figsize=(3.6 * colunas, 3.2 * linhas), dpi=150)
    fig.patch.set_facecolor("#ffffff")
    eixos_flat = list(eixos.flat) if qtd > 1 else [eixos]

    for idx, peca in enumerate(ordenadas):
        ax = eixos_flat[idx]
        ax.set_facecolor("#f8fafc")
        cor_fundo, cor_borda, _ = CORES_CATEGORIA.get(peca.categoria, ("#cbd5e1", "#334155", "Peça"))
        lx, ly, lz = peca.dimensoes_mm

        if lz >= 10.0 or peca.categoria in ("marquise", "claraboia", "cobertura", "base", "led"):
            # Render 3D isométrico sombreado REAL da peça!
            m = manifold_para_trimesh(peca.solido_base)
            v = np.asarray(m.vertices, dtype=np.float64)
            f = np.asarray(m.faces, dtype=np.int32)
            rgb = rgb_cat.get(peca.categoria, (0.88, 0.90, 0.94))
            u0, u1, v0, v1 = _desenhar_malhas_sombreadas(
                ax, [(v, f, rgb, 0.0)], azim_graus=-52.0, elev_graus=26.0
            )
            pad_u = max((u1 - u0) * 0.12, 2.0)
            pad_v = max((v1 - v0) * 0.12, 2.0)
            ax.set_xlim(u0 - pad_u, u1 + pad_u)
            ax.set_ylim(v0 - pad_v, v1 + pad_v)
        else:
            _desenhar_silhueta_real_peca(ax, peca, cor_fundo, cor_borda)
            pad = max(lx, ly) * 0.12 + 2.0
            ax.set_xlim(-pad, lx + pad)
            ax.set_ylim(-pad, ly + pad)

        ax.set_aspect("equal", adjustable="box")
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_edgecolor("#cbd5e1")
            spine.set_linewidth(1.0)

        badge_ams = " [AMS]" if peca.solido_ams is not None else ""
        ax.set_title(
            f"{peca.codigo}{badge_ams}\n{lx:.0f} × {ly:.0f} × {lz:.1f} mm",
            fontsize=8.5,
            fontweight="bold",
            color=cor_borda,
            pad=5,
        )

    for j in range(qtd, len(eixos_flat)):
        eixos_flat[j].axis("off")

    cats_presentes = {p.categoria for p in ordenadas}
    handles = [
        patches.Patch(facecolor=cf, edgecolor=cb, label=rot)
        for cat, (cf, cb, rot) in CORES_CATEGORIA.items()
        if cat in cats_presentes
    ]

    fig.suptitle(
        f"Catálogo 3D Real de Todas as {qtd} Peças da Maquete (Prontas para Bambu Lab A1)",
        fontsize=15,
        fontweight="bold",
        color="#0f172a",
        y=0.992,
    )
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.962),
               ncol=min(6, len(handles)), fontsize=9.5, frameon=True)

    plt.tight_layout(rect=[0.005, 0.005, 0.995, 0.935])
    plt.savefig(caminho_png, facecolor="#ffffff")
    plt.close(fig)
    return caminho_png


# Explicação simples da função acima:
# Monta um grande "catálogo de vitrine" com a foto real de cima de TODAS as peças
# (por exemplo, todas as 52 peças do Madalosso) para o cliente ver cada janela,
# cada encaixe e o nível profissional do trabalho antes mesmo de imprimir!


# ==============================================================================
# EVOLUÇÃO v2.0 — RENDERIZADOR 3D REAL SOMBREADO (LAMBERTIANO + PROFUNDIDADE REAL)
# Renderiza diretamente os triângulos verdadeiros das peças 3D que serão impressas!
# ==============================================================================


def _projetar_isometrica_e_ordenar(
    verts: np.ndarray,
    faces: np.ndarray,
    azim_graus: float = -52.0,
    elev_graus: float = 26.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Projeta vértices 3D em coordenadas 2D de câmera isométrica e calcula a
    profundidade real e o sombreamento direcional de cada triângulo.
    """
    az = math.radians(azim_graus)
    el = math.radians(elev_graus)

    # Vetor direção da câmera (apontando do objeto para o observador)
    cam = np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)], dtype=np.float64)
    up_world = np.array([0.0, 0.0, 1.0], dtype=np.float64)
    right = np.cross(up_world, cam)
    right = right / max(np.linalg.norm(right), 1e-9)
    up = np.cross(cam, right)

    # Coordenadas na tela (u, v) e profundidade ao longo da câmera (depth: maior = mais perto!)
    u = verts @ right
    v = verts @ up
    depth_v = verts @ cam

    tris_uv = np.stack([u[faces], v[faces]], axis=-1)  # (M, 3, 2)
    depth_f = depth_v[faces].mean(axis=1)              # (M,)

    # Calcula normais reais de cada triângulo para iluminação de estúdio
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    normais = np.cross(v1 - v0, v2 - v0)
    comprimento = np.linalg.norm(normais, axis=1, keepdims=True)
    normais = normais / np.maximum(comprimento, 1e-9)

    # Iluminação de estúdio (luz principal vinda de cima/frente-esquerda + preenchimento suave)
    luz1 = np.array([0.35, -0.55, 0.76], dtype=np.float64)
    luz1 /= np.linalg.norm(luz1)
    luz2 = np.array([-0.5, 0.4, 0.55], dtype=np.float64)
    luz2 /= np.linalg.norm(luz2)

    intensidade = (
        0.48
        + 0.42 * np.clip(np.abs(normais @ luz1), 0.0, 1.0)
        + 0.14 * np.clip(np.abs(normais @ luz2), 0.0, 1.0)
    )
    intensidade = np.clip(intensidade, 0.35, 1.0)

    return tris_uv, depth_f, intensidade, normais


# Explicação simples da função acima:
# Funciona como uma câmera fotográfica 3D real dentro do Python: posiciona a
# lente no mesmo ângulo do print do prédio, calcula a luz e a sombra em cada
# parede/marquise/platibanda e ordena o que está na frente do que está atrás!


def _desenhar_malhas_sombreadas(
    ax,
    lista_itens: list[tuple[np.ndarray, np.ndarray, tuple[float, float, float], float]],
    azim_graus: float = -52.0,
    elev_graus: float = 26.0,
    cor_borda: str = "none",
    largura_borda: float = 0.0,
) -> tuple[float, float, float, float]:
    """
    Desenha múltiplas malhas 3D juntas em um único eixo 2D com ordenação real de
    profundidade por triângulo (sem bugs de z-buffer!) e sombreamento de estúdio.
    Cada item = (verts, faces, cor_rgb_0a1, emissivo_0a1).
    """
    todos_uv = []
    todos_depth = []
    todas_cores = []

    for verts, faces, rgb, emissivo in lista_itens:
        if len(verts) == 0 or len(faces) == 0:
            continue
        tris_uv, depth_f, inten, _ = _projetar_isometrica_e_ordenar(verts, faces, azim_graus, elev_graus)
        # Mistura iluminação de estúdio com brilho próprio (para janelas LED acesinhas no Modo Noite!)
        fator = (1.0 - emissivo) * inten + emissivo
        r = np.clip(rgb[0] * fator, 0.0, 1.0)
        g = np.clip(rgb[1] * fator, 0.0, 1.0)
        b = np.clip(rgb[2] * fator, 0.0, 1.0)
        a = np.ones_like(r)
        cores = np.stack([r, g, b, a], axis=-1)

        todos_uv.append(tris_uv)
        todos_depth.append(depth_f)
        todas_cores.append(cores)

    if not todos_uv:
        return (0.0, 1.0, 0.0, 1.0)

    all_uv = np.concatenate(todos_uv, axis=0)
    all_depth = np.concatenate(todos_depth, axis=0)
    all_colors = np.concatenate(todas_cores, axis=0)

    # Ordena do mais distante para o mais próximo da câmera (algoritmo do pintor real!)
    ordem = np.argsort(all_depth)
    col = PolyCollection(
        all_uv[ordem],
        facecolors=all_colors[ordem],
        edgecolors=cor_borda,
        linewidths=largura_borda,
        antialiaseds=True,
    )
    ax.add_collection(col)

    u_min = float(all_uv[:, :, 0].min())
    u_max = float(all_uv[:, :, 0].max())
    v_min = float(all_uv[:, :, 1].min())
    v_max = float(all_uv[:, :, 1].max())
    return (u_min, u_max, v_min, v_max)


# Explicação simples da função acima:
# Pinta todos os triângulos reais do prédio (paredes, marquises, claraboias,
# telhado, base e janelas) do fundo para a frente com luz e sombra de estúdio.


def _caixas_janelas_para_malha(janelas_3d_mm: list[tuple[np.ndarray, np.ndarray]]) -> tuple[np.ndarray, np.ndarray]:
    """Cria pequenos blocos luminosos exatamente dentro dos vãos reais das janelas externas."""
    verts_list = []
    faces_list = []
    offset = 0
    faces_cubo = np.array(
        [
            [0, 1, 2], [0, 2, 3],
            [4, 6, 5], [4, 7, 6],
            [0, 4, 5], [0, 5, 1],
            [2, 6, 7], [2, 7, 3],
            [0, 3, 7], [0, 7, 4],
            [1, 5, 6], [1, 6, 2],
        ],
        dtype=np.int32,
    )
    for vmin, vmax in janelas_3d_mm:
        # Expande 0,8 mm para garantir que o vidro/LED apareça nítido dentro do vão da parede engrossada
        x0, y0, z0 = vmin - 0.8
        x1, y1, z1 = vmax + 0.8
        v = np.array(
            [
                [x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1],
            ],
            dtype=np.float64,
        )
        verts_list.append(v)
        faces_list.append(faces_cubo + offset)
        offset += 8
    if not verts_list:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int32)
    return np.vstack(verts_list), np.vstack(faces_list)


# Explicação simples da função acima:
# Coloca o brilho das janelas com acetato fosco exatamente dentro de cada vão
# real das fachadas para mostrar no render 3D o efeito do LED aceso!


def gerar_render_3d_real_sombreado(projeto, caminho_png: Path) -> Path:
    """
    Renderiza a MALHA 3D REAL das peças que serão impressas (casca com degraus de
    platibanda, todas as marquises, claraboias, barrilete, cobertura e base) em
    Branco Arquitetônico (MODO DIA) e com LED Quente (MODO NOITE).
    """
    mont = projeto.montagem_3d_real
    malhas_prontas: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for chave in ("base", "casca", "marquises", "cobertura", "claraboias"):
        sol = mont.get(chave)
        if sol is not None and not sol.is_empty():
            m = manifold_para_trimesh(sol)
            malhas_prontas[chave] = (np.asarray(m.vertices, dtype=np.float64), np.asarray(m.faces, dtype=np.int32))

    jan_v, jan_f = _caixas_janelas_para_malha(getattr(projeto, "janelas_3d_mm", []))

    fig, (ax_dia, ax_noite) = plt.subplots(1, 2, figsize=(17, 6.8), dpi=170)
    fig.patch.set_facecolor("#0b1120")

    # MODO DIA — Branco Arquitetônico de Estúdio + Esquadrias Grafite Escuro
    ax_dia.set_facecolor("#e8eef5")
    itens_dia = []
    if "base" in malhas_prontas:
        itens_dia.append((*malhas_prontas["base"], (0.86, 0.88, 0.91), 0.0))
    if "casca" in malhas_prontas:
        itens_dia.append((*malhas_prontas["casca"], (0.97, 0.97, 0.96), 0.0))
    if "marquises" in malhas_prontas:
        itens_dia.append((*malhas_prontas["marquises"], (1.0, 1.0, 1.0), 0.05))
    if "cobertura" in malhas_prontas:
        itens_dia.append((*malhas_prontas["cobertura"], (0.91, 0.93, 0.95), 0.0))
    if "claraboias" in malhas_prontas:
        itens_dia.append((*malhas_prontas["claraboias"], (0.78, 0.85, 0.92), 0.1))
    if len(jan_v) > 0:
        itens_dia.append((jan_v, jan_f, (0.18, 0.22, 0.28), 0.15))

    u0, u1, v0, v1 = _desenhar_malhas_sombreadas(ax_dia, itens_dia, azim_graus=-52.0, elev_graus=25.0)
    pad_u = (u1 - u0) * 0.06
    pad_v = (v1 - v0) * 0.12
    ax_dia.set_xlim(u0 - pad_u, u1 + pad_u)
    ax_dia.set_ylim(v0 - pad_v, v1 + pad_v)
    ax_dia.set_aspect("equal")
    ax_dia.set_xticks([])
    ax_dia.set_yticks([])
    ax_dia.set_title("MODO DIA — Malha 3D Real (PLA Branco Arquitetônico + Esquadrias Grafite)",
                     fontsize=10.2, fontweight="bold", color="#f8fafc", pad=10)

    # MODO NOITE — Maquete Real com Iluminação Interna em LED Quente (3000K)
    ax_noite.set_facecolor("#090f1d")
    itens_noite = []
    if "base" in malhas_prontas:
        itens_noite.append((*malhas_prontas["base"], (0.24, 0.27, 0.34), 0.0))
    if "casca" in malhas_prontas:
        itens_noite.append((*malhas_prontas["casca"], (0.34, 0.37, 0.44), 0.0))
    if "marquises" in malhas_prontas:
        itens_noite.append((*malhas_prontas["marquises"], (0.42, 0.44, 0.50), 0.0))
    if "cobertura" in malhas_prontas:
        itens_noite.append((*malhas_prontas["cobertura"], (0.27, 0.30, 0.37), 0.0))
    if "claraboias" in malhas_prontas:
        itens_noite.append((*malhas_prontas["claraboias"], (1.0, 0.85, 0.38), 0.88))
    if len(jan_v) > 0:
        itens_noite.append((jan_v, jan_f, (1.0, 0.84, 0.32), 0.92))

    _desenhar_malhas_sombreadas(ax_noite, itens_noite, azim_graus=-52.0, elev_graus=25.0)
    ax_noite.set_xlim(u0 - pad_u, u1 + pad_u)
    ax_noite.set_ylim(v0 - pad_v, v1 + pad_v)
    ax_noite.set_aspect("equal")
    ax_noite.set_xticks([])
    ax_noite.set_yticks([])
    ax_noite.set_title("MODO NOITE — Malha 3D Real com LED Quente nas Janelas e Claraboias",
                       fontsize=10.2, fontweight="bold", color="#f8fafc", pad=10)

    lx, ly, lz = projeto.dimensoes_maquete_cm
    fig.suptitle(
        f"Modelo 3D REAL das Peças de Impressão — Escala 1:{projeto.escala_denominador:g}  |  {lx:.1f} × {ly:.1f} × {lz:.1f} cm",
        fontsize=13.5,
        fontweight="bold",
        color="#f8fafc",
        y=0.97,
    )
    plt.tight_layout(rect=[0.01, 0.01, 0.99, 0.92])
    plt.savefig(caminho_png, facecolor=fig.get_facecolor())
    plt.close(fig)
    return caminho_png


# Explicação simples da função acima:
# Mostra o modelo 3D VERDADEIRO que vai sair da impressora (com todas as
# marquises, platibandas em degrau, barrilete, claraboias e janelas) tanto de
# dia (branco arquitetônico) quanto à noite (com o LED quente brilhando)!


def gerar_vista_explodida_3d_real(projeto, caminho_png: Path) -> Path:
    """
    Gera a Vista Explodida em 5 camadas usando as MALHAS 3D REAIS do prédio:
    Base Técnica -> Casca Externa Oca -> Marquises + Torre LED -> Cobertura Removível -> Claraboias.
    """
    mont = projeto.montagem_3d_real
    fig, ax = plt.subplots(figsize=(15, 9), dpi=165)
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#f8fafc")

    # Calcula altura da casca para definir o espaçamento vertical elegante entre as camadas
    b_casca = mont["casca"].bounding_box() if "casca" in mont else (0, 0, 0, 400, 200, 80)
    alt_ref = max(65.0, float(b_casca[5] - b_casca[2]))
    gap = alt_ref * 0.95

    camadas_cfg = [
        ("base", 0.0, (0.98, 0.85, 0.45), "#92400e",
         "1. BASE TÉCNICA OCA\n(contorno exato do prédio +\ncanal oculto p/ cabo do LED)"),
        ("casca", gap * 0.75, (0.93, 0.95, 0.98), "#1e3a8a",
         "2. CASCA EXTERNA REAL (OCA)\n(paredes externas, platibandas em degrau,\nACM, barrilete e todas as janelas vazadas)"),
        ("marquises", gap * 1.85, (0.56, 0.84, 0.98), "#0369a1",
         "3. MARQUISES SEPARADAS + TORRE LED\n(impressas planas SEM suporte +\ntorre central p/ fita LED 360°)"),
        ("cobertura", gap * 2.75, (0.85, 0.76, 0.98), "#6b21a8",
         "4. COBERTURA REAL REMOVÍVEL\n(telhados em degrau apoiados sem cola\np/ abrir e dar manutenção no LED)"),
        ("claraboias", gap * 3.55, (0.99, 0.90, 0.40), "#a16207",
         "5. CLARABOIAS ILUMINADAS\n(peças separadas c/ acetato fosco\np/ luz do LED brilhar no telhado)"),
    ]

    itens_render = []
    ancoras_legenda = []

    for chave, dz, rgb, cor_txt, texto in camadas_cfg:
        sol = mont.get(chave)
        if sol is None or sol.is_empty():
            continue
        m = manifold_para_trimesh(sol.translate([0.0, 0.0, dz]))
        v = np.asarray(m.vertices, dtype=np.float64)
        f = np.asarray(m.faces, dtype=np.int32)
        itens_render.append((v, f, rgb, 0.05))

        # Na camada 3, inclui também a torre central de LED destacada em laranja
        if chave == "marquises" and "torre_led" in mont:
            mt = manifold_para_trimesh(mont["torre_led"].translate([0.0, 0.0, dz]))
            itens_render.append((np.asarray(mt.vertices, dtype=np.float64), np.asarray(mt.faces, dtype=np.int32), (0.98, 0.56, 0.24), 0.1))

        # Calcula posição 2D projetada da borda direita desta camada para puxar a seta da legenda
        tris_uv, _, _, _ = _projetar_isometrica_e_ordenar(v, f, azim_graus=-52.0, elev_graus=24.0)
        u_dir = float(tris_uv[:, :, 0].max())
        v_med = float(np.median(tris_uv[:, :, 1]))
        ancoras_legenda.append((u_dir, v_med, cor_txt, texto))

    u0, u1, v0, v1 = _desenhar_malhas_sombreadas(ax, itens_render, azim_graus=-52.0, elev_graus=24.0)
    larg_u = u1 - u0
    x_texto = u1 + larg_u * 0.10

    # Distribui os textos verticalmente na coluna direita sem nunca sobrepor um no outro
    v_alvos = np.linspace(v0 + (v1 - v0) * 0.08, v1 - (v1 - v0) * 0.06, len(ancoras_legenda))
    for (u_dir, v_med, cor_txt, texto), v_lbl in zip(ancoras_legenda, v_alvos):
        ax.plot([u_dir + larg_u * 0.015, x_texto - larg_u * 0.02], [v_med, v_lbl],
                color=cor_txt, linestyle=":", linewidth=1.3)
        ax.scatter([u_dir + larg_u * 0.015], [v_med], color=cor_txt, s=22, zorder=50)
        ax.text(x_texto, v_lbl, texto, fontsize=9.2, fontweight="bold", color=cor_txt, va="center", ha="left")

    ax.set_xlim(u0 - larg_u * 0.06, x_texto + larg_u * 0.54)
    ax.set_ylim(v0 - (v1 - v0) * 0.08, v1 + (v1 - v0) * 0.08)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_visible(False)

    ax.set_title(
        "Vista Explodida 3D REAL — Como a Maquete Funciona por Dentro (Sistema Híbrido)",
        fontsize=14,
        fontweight="bold",
        color="#0f172a",
        pad=12,
    )
    plt.tight_layout()
    plt.savefig(caminho_png, facecolor="#ffffff")
    plt.close(fig)
    return caminho_png


# Explicação simples da função acima:
# Desmonta o prédio 3D REAL no ar em 5 camadas com setas explicativas para o
# cliente enxergar toda a engenharia de marquises, LED e manutenção fácil!
