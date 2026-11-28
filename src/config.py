"""
================================================================================
ARQUIVO: src/config.py
PARA QUE SERVE:
    Este é o "painel de controle" de todas as medidas físicas da nossa maquete
    e da impressora Bambu Lab A1. Em vez de espalhar números pelo código,
    guardamos tudo aqui em um único lugar organizado: tamanho da mesa da A1,
    grossura do bico, espessura das chapas de fachada, profundidade do rebaixo
    onde entra o acetato fosco e a folga dos encaixes.

    Se um dia você trocar de bico, de filamento ou de espessura de acetato,
    basta ajustar o número aqui e todo o sistema se adapta automaticamente.
================================================================================
"""

from dataclasses import dataclass
from pathlib import Path


# Caminho raiz da pasta do projeto no computador (calculado automaticamente)
RAIZ_PROJETO = Path(__file__).resolve().parent.parent
PASTA_ENTRADA = RAIZ_PROJETO / "entrada"
PASTA_SAIDA = RAIZ_PROJETO / "saida"


@dataclass
class ConfigImpressoraA1:
    """Guarda as medidas físicas e limites seguros da Bambu Lab A1."""

    nome: str = "Bambu Lab A1"
    mesa_x_mm: float = 256.0          # Largura total da mesa da A1 (em milímetros)
    mesa_y_mm: float = 256.0          # Profundidade total da mesa da A1 (em milímetros)
    altura_z_mm: float = 256.0        # Altura máxima da A1 (em milímetros)
    area_segura_x_mm: float = 240.0   # Limite seguro por peça (deixa margem para brim)
    area_segura_y_mm: float = 240.0   # Limite seguro por peça (deixa margem para brim)
    diametro_bico_mm: float = 0.4     # Bico padrão da Bambu A1
    espacamento_pecas_mm: float = 6.0 # Distância mínima entre peças na mesma mesa
    possui_ams: bool = True           # Indica que a impressora tem AMS Lite disponível


# Explicação simples da classe acima:
# 'ConfigImpressoraA1' funciona como a ficha técnica da sua Bambu Lab A1.
# O motor consulta esses números para nunca criar uma peça maior que a mesa.


@dataclass
class ConfigMaquete:
    """Guarda as regras de engenharia física da maquete (fachadas, acetato, LED e encaixes)."""

    # Espessura padrão das chapas de fachada (2,8 mm bloqueia luz do LED e evita empenamento)
    espessura_fachada_mm: float = 2.8
    # Espessura mínima absoluta permitida para não ficar frágil demais na escala
    espessura_minima_parede_mm: float = 2.0
    # Largura mínima de detalhes (frisos/esquadrias) para o bico de 0,4 mm conseguir imprimir (2 linhas)
    detalhe_minimo_mm: float = 0.8

    # Configurações do acetato fosco que simula os vidros por trás das janelas
    espessura_acetato_mm: float = 0.4        # Espessura média do acetato (0,3 a 0,5 mm)
    profundidade_rebaixo_mm: float = 0.8     # Degrau atrás da janela p/ acetato + fita/cola
    largura_borda_acetato_mm: float = 2.5    # Borda de apoio ao redor do vão p/ não vazar luz

    # Folga padrão dos encaixes entre peças (calibrável com a peça-teste de 15 min)
    folga_encaixe_mm: float = 0.20

    # Configurações do esqueleto interno (anéis estruturais) e passagem de LED
    largura_anel_estrutural_mm: float = 12.0  # Largura da moldura interna ("costela")
    espessura_anel_estrutural_mm: float = 3.0 # Espessura do anel para travar as fachadas
    diametro_torre_led_mm: float = 22.0       # Diâmetro do suporte central onde enrola a fita LED

    # Base técnica (embaixo) e topo removível (em cima) para manutenção do LED
    altura_base_tecnica_mm: float = 12.0      # Altura da base com espaço escondido p/ fio e botão
    canal_fio_led_largura_mm: float = 8.0     # Passagem na parte de baixo para sair o fio da fonte
    canal_fio_led_altura_mm: float = 6.0      # Altura do canal do fio


# Explicação simples da classe acima:
# 'ConfigMaquete' reúne todas as decisões de maquetaria que combinamos:
# grossura das paredes para o LED não vazar, profundidade do encaixe do acetato
# e folga exata para as peças se encaixarem sem precisar lixar.


def obter_configuracao_padrao() -> tuple[ConfigImpressoraA1, ConfigMaquete]:
    """Devolve o par de configurações padrão prontas para uso em qualquer script."""
    return ConfigImpressoraA1(), ConfigMaquete()


# Explicação simples da função acima:
# 'obter_configuracao_padrao' entrega de uma vez só as fichas técnicas da
# impressora e da maquete sempre que algum módulo do sistema precisar delas.
