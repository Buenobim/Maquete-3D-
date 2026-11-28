"""
================================================================================
ARQUIVO: src/calibrador.py
PARA QUE SERVE:
    Antes de imprimir uma maquete grande (como um prédio de 80 cm), este
    arquivo gera uma "peça-teste" pequena que leva cerca de 15 a 20 minutos
    para imprimir na Bambu Lab A1 e gasta menos de 25 gramas de PLA.

    Ela testa duas coisas fundamentais de uma só vez:
    1) FOLGA DOS ENCAIXES: Tem 3 rasgos com folgas diferentes (0,15 mm, 0,20 mm
       e 0,25 mm) e um pino de teste. Você encaixa o pino nos 3 e vê qual trava
       firme e reto no seu filamento.
    2) JANELA + ACETATO + LED: Tem uma janela vazada real com o rebaixo de
       0,8 mm atrás (na parede de 2,8 mm). Você corta um quadradinho de acetato
       fosco (24 x 19 mm), encaixa atrás e acende a lanterna do celular para
       conferir o efeito da luz e se não há vazamento pelas bordas.
================================================================================
"""

from pathlib import Path
import manifold3d as mf
import numpy as np
import trimesh
import matplotlib
matplotlib.use("Agg")  # Usa modo sem janela gráfica para salvar imagens direto em arquivo
import matplotlib.pyplot as plt
import matplotlib.patches as patches

from src.config import PASTA_SAIDA, obter_configuracao_padrao


def manifold_para_trimesh(solido: mf.Manifold) -> trimesh.Trimesh:
    """Converte um sólido matemático do Manifold3D para uma malha Trimesh pronta para STL."""
    mesh = solido.to_mesh()
    vertices = np.asarray(mesh.vert_properties)[:, :3]
    faces = np.asarray(mesh.tri_verts)
    return trimesh.Trimesh(vertices=vertices, faces=faces, process=False)


# Explicação simples da função acima:
# O Manifold3D faz contas matemáticas perfeitas de cortes e furos, e o Trimesh
# sabe salvar isso em arquivo .stl para o fatiador. Esta função faz a ponte entre os dois.


def criar_caixa(largura_x: float, profundidade_y: float, altura_z: float,
                pos_x: float = 0.0, pos_y: float = 0.0, pos_z: float = 0.0) -> mf.Manifold:
    """Cria um bloco retangular posicionado a partir do canto inferior esquerdo (pos_x, pos_y, pos_z)."""
    return mf.Manifold.cube([largura_x, profundidade_y, altura_z], center=False).translate(
        [pos_x, pos_y, pos_z]
    )


# Explicação simples da função acima:
# Cria um "tijolinho" 3D com largura, profundidade e altura exatas e coloca
# esse tijolinho no ponto escolhido da mesa (em milímetros).


def criar_peca_parede_teste(folgas: tuple[float, float, float] = (0.15, 0.20, 0.25)) -> mf.Manifold:
    """
    Constrói a mini-parede de teste (72 x 52 x 2,8 mm) deitada na mesa:
    - Parte de cima: janela vazada de 20 x 15 mm com rebaixo traseiro p/ acetato.
    - Parte de baixo: 3 encaixes fêmea com folgas de 0,15 / 0,20 / 0,25 mm,
      identificados por 1, 2 e 3 pontinhos em baixo-relevo acima de cada rasgo.
    """
    _, cfg_maq = obter_configuracao_padrao()

    largura = 72.0
    altura_placa = 52.0
    espessura = cfg_maq.espessura_fachada_mm  # 2,8 mm padrão

    # 1. Placa base sólida da mini-parede
    placa = criar_caixa(largura, altura_placa, espessura)

    # 2. Abertura da janela vazada (20 x 15 mm) centralizada na metade superior
    jan_larg = 20.0
    jan_alt = 15.0
    jan_x = (largura - jan_larg) / 2.0
    jan_y = 30.0
    furo_janela = criar_caixa(jan_larg, jan_alt, espessura + 2.0, jan_x, jan_y, -1.0)
    placa = placa - furo_janela

    # 3. Rebaixo na face inferior (z = 0 até profundidade_rebaixo_mm) para encaixar o acetato fosco
    borda = cfg_maq.largura_borda_acetato_mm      # 2,5 mm ao redor de toda a janela
    prof_rebaixo = cfg_maq.profundidade_rebaixo_mm # 0,8 mm de profundidade
    rebaixo_acetato = criar_caixa(
        jan_larg + 2 * borda,
        jan_alt + 2 * borda,
        prof_rebaixo + 0.5,
        jan_x - borda,
        jan_y - borda,
        -0.5,
    )
    placa = placa - rebaixo_acetato

    # 4. Pequena moldura decorativa na face externa (topo, z = espessura) ao redor da janela
    #    Serve para testar a nitidez de frisos de 1,0 mm no bico de 0,4 mm
    larg_moldura = 1.2
    alt_moldura = 0.8
    moldura_ext = criar_caixa(
        jan_larg + 2 * larg_moldura,
        jan_alt + 2 * larg_moldura,
        alt_moldura,
        jan_x - larg_moldura,
        jan_y - larg_moldura,
        espessura,
    )
    moldura_furo = criar_caixa(jan_larg, jan_alt, alt_moldura + 2.0, jan_x, jan_y, espessura - 1.0)
    placa = placa + (moldura_ext - moldura_furo)

    # 5. Três rasgos de encaixe na borda inferior (y = 0) com folgas diferentes
    #    O pino de teste tem largura nominal de 10,0 mm e profundidade de encaixe de 8,0 mm
    larg_pino_nominal = 10.0
    prof_rasgo = 8.0
    centros_x = [14.0, 36.0, 58.0]

    for indice, (cx, folga) in enumerate(zip(centros_x, folgas), start=1):
        # Cada lado do rasgo ganha a folga configurada (total = largura + 2 * folga)
        larg_rasgo = larg_pino_nominal + (2.0 * folga)
        rasgo = criar_caixa(
            larg_rasgo,
            prof_rasgo + 1.0,
            espessura + 2.0,
            cx - larg_rasgo / 2.0,
            -1.0,
            -1.0,
        )
        placa = placa - rasgo

        # Marca 1, 2 ou 3 furinhos rasos (0,6 mm) acima de cada encaixe para identificar na mão:
        # 1 ponto = 0,15 mm | 2 pontos = 0,20 mm | 3 pontos = 0,25 mm
        espacamento_pontos = 3.2
        inicio_x = cx - ((indice - 1) * espacamento_pontos) / 2.0
        for p in range(indice):
            px = inicio_x + p * espacamento_pontos
            ponto = mf.Manifold.cylinder(
                height=1.0, radius_low=1.0, circular_segments=24, center=False
            ).translate([px, prof_rasgo + 4.5, espessura - 0.6])
            placa = placa - ponto

    return placa


# Explicação simples da função acima:
# Desenha a parede de teste completa: cria a chapa de 2,8 mm, fura a janela,
# cava o degrau atrás para o acetato, adiciona uma moldurinha na frente e abre
# os 3 encaixes numerados com 1, 2 e 3 pontinhos.


def criar_peca_pino_teste() -> mf.Manifold:
    """
    Constrói a peça "macho" (formato de T) com pino exato de 10,0 x 8,0 x 2,8 mm
    para você testar nos 3 rasgos da mini-parede e sentir qual encaixe fica ideal.
    """
    _, cfg_maq = obter_configuracao_padrao()
    espessura = cfg_maq.espessura_fachada_mm

    # Corpo de segurar com os dedos (24 x 14 mm)
    cabo = criar_caixa(24.0, 14.0, espessura, 0.0, 0.0, 0.0)
    # Pino central exato de 10,0 mm de largura por 8,0 mm de comprimento
    pino = criar_caixa(10.0, 8.0, espessura, 7.0, 14.0, 0.0)
    return cabo + pino


# Explicação simples da função acima:
# Cria a pecinha em forma de "T" que funciona como a chave de teste para
# experimentar nos três encaixes da placa.


def salvar_preview_calibrador(caminho_png: Path, folgas: tuple[float, float, float]) -> None:
    """Desenha uma planta técnica simples em PNG para conferência visual antes de imprimir."""
    fig, ax = plt.subplots(figsize=(9, 5.5), dpi=150)
    ax.set_facecolor("#f7f9fc")

    # Placa principal (72 x 52 mm)
    ax.add_patch(patches.Rectangle((0, 0), 72, 52, facecolor="#dce6f2", edgecolor="#1e3a5f", linewidth=2))

    # Rebaixo traseiro do acetato (linha tracejada)
    ax.add_patch(patches.Rectangle((23.5, 27.5), 25, 20, facecolor="none", edgecolor="#d97706",
                                   linewidth=1.5, linestyle="--", label="Rebaixo traseiro p/ acetato (25 x 20 mm, prof. 0,8 mm)"))

    # Janela vazada (20 x 15 mm)
    ax.add_patch(patches.Rectangle((26, 30), 20, 15, facecolor="#ffffff", edgecolor="#1e3a5f", linewidth=1.8))
    ax.text(36, 37.5, "JANELA\n20 x 15 mm", ha="center", va="center", fontsize=8.5, fontweight="bold", color="#1e3a5f")

    # Os 3 rasgos de encaixe
    centros_x = [14.0, 36.0, 58.0]
    for indice, (cx, folga) in enumerate(zip(centros_x, folgas), start=1):
        larg = 10.0 + 2.0 * folga
        ax.add_patch(patches.Rectangle((cx - larg / 2, 0), larg, 8.0, facecolor="#f7f9fc", edgecolor="#1e3a5f", linewidth=1.5))
        ax.text(cx, 15.5, f"{indice} pt\n±{folga:.2f} mm", ha="center", va="center", fontsize=8, fontweight="bold", color="#0f172a")
        # Desenha os pontinhos marcadores
        esp = 3.2
        ini = cx - ((indice - 1) * esp) / 2.0
        for p in range(indice):
            ax.add_patch(patches.Circle((ini + p * esp, 12.5), radius=0.9, facecolor="#1e3a5f"))

    # Peça pino ao lado (deslocada para x = 82)
    ax.add_patch(patches.Rectangle((82, 0), 24, 14, facecolor="#d1fae5", edgecolor="#065f46", linewidth=2))
    ax.add_patch(patches.Rectangle((89, 14), 10, 8, facecolor="#d1fae5", edgecolor="#065f46", linewidth=2))
    ax.text(94, 7, "PINO TESTE\n10 x 8 mm", ha="center", va="center", fontsize=8, fontweight="bold", color="#065f46")

    ax.set_xlim(-6, 114)
    ax.set_ylim(-6, 62)
    ax.set_aspect("equal")
    ax.set_xlabel("Largura na mesa da Bambu A1 (mm)")
    ax.set_ylabel("Profundidade (mm)")
    ax.set_title("Peça-Teste de Calibração — Bambu Lab A1 (Parede 2,8 mm | Rebaixo Acetato 0,8 mm)", fontsize=11, fontweight="bold")
    ax.legend(loc="upper right", fontsize=8)
    ax.grid(True, linestyle=":", alpha=0.5)

    plt.tight_layout()
    plt.savefig(caminho_png)
    plt.close(fig)


# Explicação simples da função acima:
# Desenha uma imagem 2D fácil de ler com todas as medidas da peça-teste, para
# você enxergar exatamente onde fica cada folga e onde entra o acetato.


def gerar_kit_calibracao(pasta_destino: Path | None = None) -> dict:
    """
    Gera todos os arquivos da peça-teste (STLs individuais, STL combinado e imagem PNG)
    e verifica se todas as malhas estão 100% fechadas (sem furos) para impressão 3D.
    """
    if pasta_destino is None:
        pasta_destino = PASTA_SAIDA / "calibracao"
    pasta_destino.mkdir(parents=True, exist_ok=True)

    folgas = (0.15, 0.20, 0.25)

    parede_mf = criar_peca_parede_teste(folgas)
    pino_mf = criar_peca_pino_teste()

    # Posiciona o pino ao lado da placa (com 10 mm de folga) para imprimir tudo junto
    conjunto_mf = parede_mf + pino_mf.translate([82.0, 0.0, 0.0])

    parede_mesh = manifold_para_trimesh(parede_mf)
    pino_mesh = manifold_para_trimesh(pino_mf)
    conjunto_mesh = manifold_para_trimesh(conjunto_mf)

    # Regra de qualidade: garante que nenhuma malha saiu aberta ou quebrada
    for nome, malha in [("parede", parede_mesh), ("pino", pino_mesh), ("conjunto", conjunto_mesh)]:
        if not malha.is_watertight:
            raise RuntimeError(f"Erro de qualidade: a malha '{nome}' não está 100% fechada!")

    arq_parede = pasta_destino / "calibrador_parede.stl"
    arq_pino = pasta_destino / "calibrador_pino.stl"
    arq_conjunto = pasta_destino / "calibrador_completo_bambu_a1.stl"
    arq_preview = pasta_destino / "preview_calibrador.png"

    parede_mesh.export(arq_parede)
    pino_mesh.export(arq_pino)
    conjunto_mesh.export(arq_conjunto)
    salvar_preview_calibrador(arq_preview, folgas)

    return {
        "parede_stl": str(arq_parede),
        "pino_stl": str(arq_pino),
        "conjunto_stl": str(arq_conjunto),
        "preview_png": str(arq_preview),
        "dimensoes_conjunto_mm": [round(float(v), 2) for v in conjunto_mesh.extents],
        "malha_fechada": bool(conjunto_mesh.is_watertight),
    }


# Explicação simples da função acima:
# 'gerar_kit_calibracao' junta tudo, checa se os arquivos 3D estão 100% fechados
# sem defeitos e salva os STLs e a imagem de pré-visualização na pasta 'saida/calibracao'.


if __name__ == "__main__":
    resultado = gerar_kit_calibracao()
    print("=== KIT DE CALIBRAÇÃO GERADO COM SUCESSO ===")
    for chave, valor in resultado.items():
        print(f"  {chave}: {valor}")
