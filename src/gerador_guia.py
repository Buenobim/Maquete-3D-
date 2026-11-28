"""
================================================================================
ARQUIVO: src/gerador_guia.py
PARA QUE SERVE:
    Gera o arquivo 'GUIA_DE_MONTAGEM.md' pronto para você acompanhar durante a
    impressão e montagem da maquete física. Ele reúne tudo em um só lugar:
    - Ficha técnica da maquete (escala, medidas em cm, total de mesas e PLA);
    - Configurações ideais no Bambu Studio para a sua Bambu Lab A1;
    - Passo a passo de montagem em ordem lógica (base, acetato, fachadas,
      anéis internos, fita LED na torre central e tampa removível);
    - Tabela completa de corte do acetato fosco (medida exata em milímetros
      para cada janela, já pronta para riscar com régua e cortar no estilete!).
================================================================================
"""

from __future__ import annotations

from pathlib import Path

from src.config import ConfigMaquete, obter_configuracao_padrao
from src.engenharia_maquete import ProjetoMaquetePronto


def gerar_guia_montagem(
    projeto: ProjetoMaquetePronto,
    resumo_exportacao: dict,
    caminho_md: Path,
    cfg_maq: ConfigMaquete | None = None,
) -> Path:
    """Escreve o guia completo de impressão, montagem, LED e corte de acetato em Markdown."""
    if cfg_maq is None:
        _, cfg_maq = obter_configuracao_padrao()

    lx, ly, lz = projeto.dimensoes_maquete_cm
    mesas = resumo_exportacao["mesas"]

    linhas = [
        f"# Guia de Impressão e Montagem — {projeto.nome_projeto}",
        "",
        "## 1. Ficha Técnica da Maquete",
        "",
        f"- **Escala:** `1:{projeto.escala_denominador:g}`",
        f"- **Dimensões finais montadas:** `{lx:.1f} cm` (largura) × `{ly:.1f} cm` (profundidade) × `{lz:.1f} cm` (altura)",
        f"- **Total de peças geradas:** `{resumo_exportacao['total_pecas']}` peças (todas validadas `<= 240 × 240 mm`)",
        f"- **Mesas na Bambu Lab A1:** `{resumo_exportacao['total_mesas']}` mesas (arquivos `.3mf` prontos em `mesas_3mf/`)",
        f"- **Consumo estimado de filamento PLA:** `~{resumo_exportacao['peso_estimado_pla_g']:.0f} g`",
        f"- **Modo de cor:** {'Base 1 cor + Esquadrias na AMS (Slot 2)' if projeto.usar_ams_esquadrias else '100% Monocromático (para pintura manual)'}",
        f"- **Folga dos encaixes usada:** `±{cfg_maq.folga_encaixe_mm:.2f} mm`",
        "",
        "---",
        "",
        "## 2. Configurações Recomendadas no Bambu Studio (Bambu Lab A1)",
        "",
        "- **Material:** PLA padrão (evite PLA Matte se quiser paredes mais rígidas; PLA branco ou cinza claro é ótimo como base para pintar).",
        "- **Bico / Altura de camada:** Bico `0,4 mm`, camada `0,16 mm` (ou `0,20 mm` na base e anéis internos para ganhar tempo).",
        "- **Paredes (Wall loops):** `3` paredes — ajuda a bloquear vazamento de luz do LED.",
        "- **Preenchimento (Infill):** `15%` padrão **Gyroid** (nunca use Grid para evitar que o bico raspe em peças finas).",
        "- **Suportes:** **DESLIGADOS** (todas as chapas foram desenhadas deitadas justamente para imprimir sem suporte!).",
        "- **Aderência na mesa:** Use *Brim* externo de `4 mm` (ou *mouse ears* nos cantos) se o ambiente estiver frio/com vento.",
        "- **Nas mesas marcadas com `AMS`:** Ao abrir o `.3mf`, confirme no Bambu Studio o **Slot 1** (cor da fachada) para os itens `_BASE` e o **Slot 2** (cor da esquadria) para os itens `_AMS`.",
        "",
        "---",
        "",
        "## 3. Mapa das Mesas de Impressão (`.3mf`)",
        "",
        "| Mesa | Arquivo `.3mf` | Modo | Qtd. Peças | Peças incluídas |",
        "| :--- | :--- | :--- | :---: | :--- |",
    ]

    for m in mesas:
        cods = ", ".join(it.peca.codigo for it in m.itens)
        modo = "AMS (2 cores)" if m.usa_ams else "1 Cor"
        nome_arq = m.arquivo_3mf.name if m.arquivo_3mf else "-"
        linhas.append(f"| Mesa {m.numero:02d} | `{nome_arq}` | {modo} | {len(m.itens)} | {cods} |")

    linhas.extend(
        [
            "",
            "---",
            "",
            "## 4. Passo a Passo de Montagem (Sistema Híbrido + Acetato + LED)",
            "",
            "1. **Teste a seco primeiro:** Encaixe as emendas rabo-de-andorinha (`-A`, `-B`, ...) sem cola para conferir que tudo alinhou perfeitamente.",
            "2. **Pintura (se for pintar):** Pinte todas as chapas de fachada **antes** de colar o acetato fosco! *(Dica de ouro: dê uma demão fina de tinta preta ou prata por dentro das paredes caso queira 100% de bloqueio de luz do LED — a prata ainda reflete e espalha melhor a iluminação!)*",
            "3. **Instalação do Acetato Fosco:** Corte cada retângulo conforme a tabela da Seção 5 abaixo e encaixe no rebaixo traseiro de `0,8 mm` atrás de cada janela. Fixe pelas bordas com **cola branca PVA, cola UV ou fita dupla-face fina** *(evite supercola/cianoacrilato perto do acetato, pois o vapor pode manchar)*.",
            "4. **Base Técnica + Fio do LED:** Una as peças `BASE-*`, passe o cabo da fita LED pelo canal inferior escondido até o furo central.",
            "5. **Fachadas do Térreo (`V1-*`) + Anel Interno (`ANEL-V1-*`):** Encaixe as chapas `V1-*` na canaleta da base (confira o código gravado no verso de cada peça!) e trave por cima com o anel estrutural `ANEL-V1-*`.",
            "6. **Pavimento Superior (se houver):** Encaixe a cobertura intermediária vazada `COB-V1-*`, depois suba as chapas `V2-*` e o anel `ANEL-V2-*`.",
            "7. **Torre Central de LED:** Enrole a fita LED em espiral na peça `TORRE-LED-*`, conecte ao cabo da base, encaixe a torre no centro dos anéis e **teste aceso no escuro** antes de fechar.",
            "8. **Tampa Superior Removível:** Apoie a tampa `COB-V2-*` por cima (o batente interno trava sozinho — **NÃO cole** esta tampa para manter acesso fácil ao LED!).",
            "",
            "---",
            "",
            "## 5. Tabela de Corte do Acetato Fosco",
            "",
            f"Total de janelas/portas vazadas para aplicar acetato: **{len(projeto.cortes_acetato)}**.",
            "",
        ]
    )

    if projeto.cortes_acetato:
        linhas.extend(
            [
                "| Peça (código no verso) | Tipo | Vão da janela (mm) | **Cortar acetato em (mm)** |",
                "| :--- | :--- | :---: | :---: |",
            ]
        )
        for c in projeto.cortes_acetato:
            linhas.append(
                f"| `{c.codigo_peca}` | {c.tipo_abertura} | {c.largura_vao_mm:.1f} × {c.altura_vao_mm:.1f} | **{c.largura_corte_mm:.1f} × {c.altura_corte_mm:.1f}** |"
            )
    else:
        linhas.append("_Nenhuma janela ficou acima do tamanho mínimo imprimível (2,2 mm) nesta escala._")

    caminho_md.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return caminho_md


# Explicação simples da função acima:
# Escreve todo o manual de montagem em texto bem fácil de ler e salva como
# 'GUIA_DE_MONTAGEM.md' na pasta de saída do projeto.
