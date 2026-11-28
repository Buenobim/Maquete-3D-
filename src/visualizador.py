"""
================================================================================
ARQUIVO: src/visualizador.py
PARA QUE SERVE:
    Antes de você gastar 1 grama de filamento na impressora, este arquivo gera
    duas imagens super fáceis de entender para conferência visual aqui no chat:

    1) preview_mesas_a1.png: Mostra um mapa colorido de TODAS as mesas de
       256 x 256 mm da sua Bambu Lab A1, com cada peça desenhada no lugar exato,
       seu código e a linha tracejada da área segura (240 x 240 mm).
    2) preview_3d_montada.png: Mostra uma visualização 3D isométrica da casca
       externa da maquete montada (com volumes, janelas e proporção real).
================================================================================
"""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

from src.config import ConfigImpressoraA1, obter_configuracao_padrao
from src.extrator_envoltoria import EnvoltoriaExtraida
from src.montador_bambu import MesaBambu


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
            # Escreve o código dentro da peça se houver espaço suficiente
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

    # Esconde subgráficos extras vazios
    for j in range(qtd, len(eixos_flat)):
        eixos_flat[j].axis("off")

    # Legenda geral logo abaixo do título sem sobreposição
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


def gerar_preview_3d_montada(
    envoltoria: EnvoltoriaExtraida,
    escala_denominador: float,
    caminho_png: Path,
) -> Path:
    """Desenha uma pré-visualização 3D isométrica da maquete montada (fachadas + janelas + telhado)."""
    fator_cm = 100.0 / escala_denominador  # metros -> centímetros na maquete
    fig = plt.figure(figsize=(11, 7), dpi=140)
    ax = fig.add_subplot(111, projection="3d")
    ax.set_facecolor("#f8fafc")

    faces_paredes = []
    faces_janelas = []
    faces_tetos = []

    for vol in envoltoria.volumes:
        # Teto do volume
        pts_teto = [(x * fator_cm, y * fator_cm, vol.z_topo_m * fator_cm) for x, y in vol.poligono_externo_xy]
        if len(pts_teto) >= 3:
            faces_tetos.append(pts_teto)

        for f in vol.fachadas:
            x0, y0 = f.ponto_inicio_xy[0] * fator_cm, f.ponto_inicio_xy[1] * fator_cm
            x1, y1 = f.ponto_fim_xy[0] * fator_cm, f.ponto_fim_xy[1] * fator_cm
            z0, z1 = f.z_base_m * fator_cm, f.z_topo_m * fator_cm

            faces_paredes.append([(x0, y0, z0), (x1, y1, z0), (x1, y1, z1), (x0, y0, z1)])

            # Desenha as janelas iluminadas (amarelo-ouro simulando o LED atrás do acetato fosco!)
            if f.comprimento_m > 0.01:
                dx = (f.ponto_fim_xy[0] - f.ponto_inicio_xy[0]) / f.comprimento_m
                dy = (f.ponto_fim_xy[1] - f.ponto_inicio_xy[1]) / f.comprimento_m
                nx, ny = f.normal_externa_xy
                off = 0.08  # leve deslocamento para fora para destacar no desenho 3D
                for ab in f.aberturas:
                    ax0 = (f.ponto_inicio_xy[0] + dx * ab.u_inicio_m) * fator_cm + nx * off
                    ay0 = (f.ponto_inicio_xy[1] + dy * ab.u_inicio_m) * fator_cm + ny * off
                    ax1 = (f.ponto_inicio_xy[0] + dx * ab.u_fim_m) * fator_cm + nx * off
                    ay1 = (f.ponto_inicio_xy[1] + dy * ab.u_fim_m) * fator_cm + ny * off
                    az0 = (f.z_base_m + ab.v_base_m) * fator_cm
                    az1 = (f.z_base_m + ab.v_topo_m) * fator_cm
                    faces_janelas.append([(ax0, ay0, az0), (ax1, ay1, az0), (ax1, ay1, az1), (ax0, ay0, az1)])

    if faces_paredes:
        p_col = Poly3DCollection(faces_paredes, facecolors="#e2e8f0", edgecolors="#475569", linewidths=0.7, alpha=0.92)
        p_col.set_zsort("average")
        ax.add_collection3d(p_col)
    if faces_tetos:
        t_col = Poly3DCollection(faces_tetos, facecolors="#cbd5e1", edgecolors="#334155", linewidths=0.8, alpha=0.95)
        t_col.set_zsort("average")
        ax.add_collection3d(t_col)
    if faces_janelas:
        j_col = Poly3DCollection(faces_janelas, facecolors="#facc15", edgecolors="#854d0e", linewidths=0.9, alpha=1.0)
        j_col.set_zsort("min")
        ax.add_collection3d(j_col)

    lx = envoltoria.largura_x_m * fator_cm
    ly = envoltoria.profundidade_y_m * fator_cm
    lz = envoltoria.altura_z_m * fator_cm
    maior = max(lx, ly, lz, 10.0)

    ax.set_xlim(0, lx)
    ax.set_ylim(0, ly)
    ax.set_zlim(0, max(lz * 1.4, maior * 0.35))
    ax.set_box_aspect((lx, ly, max(lz * 1.4, maior * 0.35)))
    ax.view_init(elev=26, azim=-58)
    ax.set_xlabel("Largura (cm)")
    ax.set_ylabel("Profundidade (cm)")
    ax.set_zlabel("Altura (cm)")
    ax.set_title(
        f"Pré-visualização 3D da Maquete Montada — Escala 1:{escala_denominador:g}\n"
        f"Dimensões finais: {lx:.1f} × {ly:.1f} × {lz:.1f} cm (janelas em amarelo = efeito LED + acetato)",
        fontsize=11,
        fontweight="bold",
    )

    plt.tight_layout()
    plt.savefig(caminho_png)
    plt.close(fig)
    return caminho_png


# Explicação simples da função acima:
# Monta uma imagem 3D simulando como o prédio inteiro vai ficar depois de colado,
# inclusive com as janelas amarelinhas simulando o brilho da fita LED por dentro!
