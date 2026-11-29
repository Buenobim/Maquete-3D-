"""
================================================================================
ARQUIVO: src/pipeline.py
PARA QUE SERVE:
    Este é o "botão único" que liga todas as etapas do nosso motor em sequência:
      1) Extrai a casca externa limpa do arquivo .ifc (descartando interior/cercas);
      2) Aplica a escala escolhida (ou a altura final em cm, como '80 cm');
      3) Gera todas as peças do Sistema Híbrido (chapas deitadas c/ rebaixo de
         acetato, anéis internos c/ suporte de LED, base técnica, coberturas e
         torre de LED), já divididas com encaixes rabo-de-andorinha <= 240 mm;
      4) Empacota tudo em arquivos .3mf por mesa da Bambu Lab A1 + .stl avulsos;
      5) Gera as pré-visualizações PNG (mesas da A1 + vista 3D montada) e o
         GUIA_DE_MONTAGEM.md com a tabela exata de corte do acetato fosco!

    Exemplo de uso no terminal:
      python -m src.pipeline entrada/madalosso/modelo.ifc --escala 150 --ams
      python -m src.pipeline entrada/predio8andares/predio.ifc --altura-cm 80
================================================================================
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.config import PASTA_SAIDA, obter_configuracao_padrao
from src.engenharia_maquete import (
    gerar_pecas_maquete,
    gerar_pecas_maquete_3d_real,
    gerar_pecas_maquete_com_interior,
)
from src.extrator_envoltoria import (
    extrair_envoltoria_ifc,
    extrair_modelo_3d_completo_com_interior,
    extrair_modelo_3d_real,
)
from src.gerador_guia import gerar_apresentacao_comercial_html, gerar_guia_montagem
from src.montador_bambu import exportar_projeto_bambu
from src.visualizador import (
    exportar_3d_montado_e_explodido,
    gerar_auditoria_4_vistas,
    gerar_catalogo_todas_pecas,
    gerar_prancha_andares_interiores,
    gerar_preview_3d_montada,
    gerar_preview_mesas_a1,
    gerar_render_3d_real_sombreado,
    gerar_vista_explodida_3d,
    gerar_vista_explodida_total_png,
)


def executar_pipeline_completo(
    caminho_ifc: Path,
    pasta_saida: Path | None = None,
    escala_denominador: float | None = None,
    altura_desejada_cm: float | None = None,
    usar_ams_esquadrias: bool = True,
    folga_encaixe_mm: float | None = None,
    modo_3d_real: bool = True,
    com_interior: bool = False,
) -> dict:
    """Executa o fluxo completo IFC -> Maquete pronta para Bambu Lab A1 (Modo 1 Oca LED ou Modo 2 Com Interior)."""
    caminho_ifc = Path(caminho_ifc)
    if pasta_saida is None:
        pasta_saida = PASTA_SAIDA / caminho_ifc.stem
    pasta_saida.mkdir(parents=True, exist_ok=True)

    cfg_a1, cfg_maq = obter_configuracao_padrao()
    if folga_encaixe_mm is not None:
        cfg_maq.folga_encaixe_mm = folga_encaixe_mm

    # Sempre gera o comparativo visual de limpeza da envoltória (Antes vs. Depois)
    envoltoria, preview_env = extrair_envoltoria_ifc(caminho_ifc, pasta_saida)

    if com_interior:
        # Motor v3.0 (Modo 2): Pavimentos Empilháveis com Interior Completo (paredes internas, escadas, portas e móveis!)
        modelo_real = extrair_modelo_3d_completo_com_interior(caminho_ifc, pasta_saida)
        projeto = gerar_pecas_maquete_com_interior(
            modelo_real=modelo_real,
            escala_denominador=escala_denominador,
            altura_desejada_cm=altura_desejada_cm,
            usar_ams_esquadrias=usar_ams_esquadrias,
            cfg_a1=cfg_a1,
            cfg_maq=cfg_maq,
        )
    elif modo_3d_real:
        # Motor v2.4 (Modo 1): preserva 100% da geometria 3D real externa (casca oca p/ LED + portas, janelas, pisos e grades)
        modelo_real = extrair_modelo_3d_real(caminho_ifc, pasta_saida)
        projeto = gerar_pecas_maquete_3d_real(
            modelo_real=modelo_real,
            escala_denominador=escala_denominador,
            altura_desejada_cm=altura_desejada_cm,
            usar_ams_esquadrias=usar_ams_esquadrias,
            cfg_a1=cfg_a1,
            cfg_maq=cfg_maq,
        )
    else:
        projeto = gerar_pecas_maquete(
            envoltoria=envoltoria,
            escala_denominador=escala_denominador,
            altura_desejada_cm=altura_desejada_cm,
            usar_ams_esquadrias=usar_ams_esquadrias,
            cfg_a1=cfg_a1,
            cfg_maq=cfg_maq,
        )

    # Etapa 3: Valida malhas, organiza mesas da A1 e exporta .3mf + .stl
    resumo_exp = exportar_projeto_bambu(projeto, pasta_saida, cfg_a1)

    # Etapa 4: Gera imagens de pré-visualização 3D reais, vista explodida total, STLs 3D montado/explodido, guia e HTML 3D!
    preview_mesas = gerar_preview_mesas_a1(resumo_exp["mesas"], pasta_saida / "preview_mesas_a1.png", cfg_a1)
    extras_3d = {}
    preview_4_vistas = None
    preview_andares = None
    if (modo_3d_real or com_interior) and projeto.montagem_3d_real:
        preview_3d = gerar_render_3d_real_sombreado(projeto, pasta_saida / "preview_3d_montada.png")
        preview_explodida = gerar_vista_explodida_total_png(projeto, pasta_saida / "preview_vista_explodida.png")
        preview_4_vistas = gerar_auditoria_4_vistas(
            projeto,
            pasta_saida / "preview_4_vistas_auditoria.png",
            volume_sobreposicao_mm3=resumo_exp.get("volume_sobreposicao_mm3", 0.0),
        )
        if com_interior:
            preview_andares = gerar_prancha_andares_interiores(projeto, pasta_saida / "preview_andares_interiores.png")
        extras_3d = exportar_3d_montado_e_explodido(projeto, pasta_saida)
    else:
        preview_3d = gerar_preview_3d_montada(envoltoria, projeto.escala_denominador, pasta_saida / "preview_3d_montada.png")
        preview_explodida = gerar_vista_explodida_3d(envoltoria, projeto.escala_denominador, pasta_saida / "preview_vista_explodida.png")
    preview_catalogo = gerar_catalogo_todas_pecas(projeto.pecas, pasta_saida / "preview_catalogo_pecas.png")
    guia_md = gerar_guia_montagem(projeto, resumo_exp, pasta_saida / "GUIA_DE_MONTAGEM.md", cfg_maq)

    capa_opcional = pasta_saida / "capa_conceito_estudio.png"
    apresentacao_html = gerar_apresentacao_comercial_html(
        projeto=projeto,
        resumo_exportacao=resumo_exp,
        imagens={
            "capa_estudio": capa_opcional if capa_opcional.exists() else None,
            "preview_3d_montada": preview_3d,
            "preview_vista_explodida": preview_explodida,
            "preview_catalogo_pecas": preview_catalogo,
            "preview_envoltoria": preview_andares if preview_andares else preview_env,
            "preview_mesas_a1": preview_mesas,
        },
        caminho_html=pasta_saida / "APRESENTACAO_CLIENTE.html",
        dados_webgl=extras_3d.get("dados_webgl"),
    )

    resumo_final = {
        "projeto": projeto.nome_projeto,
        "modo": "com_interior_empilhavel" if com_interior else "casca_oca_led",
        "escala": f"1:{projeto.escala_denominador:g}",
        "dimensoes_maquete_cm": list(projeto.dimensoes_maquete_cm),
        "usar_ams_esquadrias": projeto.usar_ams_esquadrias,
        "total_pecas": resumo_exp["total_pecas"],
        "total_mesas_a1": resumo_exp["total_mesas"],
        "peso_estimado_pla_g": resumo_exp["peso_estimado_pla_g"],
        "cortes_acetato": len(projeto.cortes_acetato),
        "pecas_invalidas": resumo_exp["pecas_invalidas"],
        "pecas_fora_limite": resumo_exp["pecas_fora_limite"],
        "colisoes_entre_pecas": resumo_exp["colisoes_entre_pecas"],
        "volume_sobreposicao_mm3": resumo_exp["volume_sobreposicao_mm3"],
        "arquivos": {
            "apresentacao_cliente_html": str(apresentacao_html),
            "stl_3d_montado": str(extras_3d["stl_montado"]) if "stl_montado" in extras_3d else None,
            "stl_3d_explodido": str(extras_3d["stl_explodido"]) if "stl_explodido" in extras_3d else None,
            "preview_4_vistas_auditoria": str(preview_4_vistas) if preview_4_vistas else None,
            "preview_andares_interiores": str(preview_andares) if preview_andares else None,
            "preview_envoltoria": str(preview_env),
            "preview_3d_montada": str(preview_3d),
            "preview_vista_explodida": str(preview_explodida),
            "preview_catalogo_pecas": str(preview_catalogo),
            "preview_mesas_a1": str(preview_mesas),
            "guia_montagem": str(guia_md),
            "pasta_3mf": resumo_exp["pasta_3mf"],
            "pasta_stl": resumo_exp["pasta_stl"],
        },
    }

    (pasta_saida / "resumo_maquete.json").write_text(
        json.dumps(resumo_final, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return resumo_final


# Explicação simples da função acima:
# Junta todas as peças do nosso sistema em um único comando: você passa o arquivo
# IFC e a escala (ou altura desejada) e ela devolve tudo pronto para imprimir!


def main() -> None:
    """Lê os argumentos da linha de comando e dispara o pipeline completo."""
    parser = argparse.ArgumentParser(description="Converte IFC em maquete híbrida pronta para Bambu Lab A1.")
    parser.add_argument("ifc", type=Path, help="Caminho do arquivo .ifc de entrada")
    parser.add_argument("--saida", type=Path, default=None, help="Pasta de saída (opcional)")
    parser.add_argument("--escala", type=float, default=None, help="Denominador da escala (ex: 150 para 1:150)")
    parser.add_argument("--altura-cm", type=float, default=None, help="Altura final desejada em cm (ex: 80)")
    parser.add_argument("--sem-ams", action="store_true", help="Gera tudo em 1 cor só (sem sub-peças AMS)")
    parser.add_argument("--folga", type=float, default=None, help="Folga de encaixe em mm (padrão: 0.20)")
    parser.add_argument(
        "--com-interior",
        action="store_true",
        help="Modo 2 (v3.0): gera pavimentos empilháveis completos com paredes internas, escadas, portas e móveis!",
    )
    args = parser.parse_args()

    resumo = executar_pipeline_completo(
        caminho_ifc=args.ifc,
        pasta_saida=args.saida,
        escala_denominador=args.escala,
        altura_desejada_cm=args.altura_cm,
        usar_ams_esquadrias=not args.sem_ams,
        folga_encaixe_mm=args.folga,
        com_interior=args.com_interior,
    )
    print(json.dumps(resumo, indent=2, ensure_ascii=False))


# Explicação simples da função acima:
# Permite rodar este arquivo diretamente pelo terminal escolhendo o arquivo IFC,
# a escala, a altura em centímetros e se quer usar a AMS ou 1 cor só.


if __name__ == "__main__":
    main()
