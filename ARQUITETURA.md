# ARQUITETURA — Maquete3D (IFC + Renders → Maquete Profissional para Bambu Lab A1)

> **Status:** Versão 1.0 — Pronta para revisão e aprovação do usuário.  
> **Repositório GitHub:** `https://github.com/Buenobim/Maquete-3D-.git`  
> **Princípio de Construção:** Mateus 7:24-27 — Construir sobre a rocha: módulos simples, bem separados, testáveis, com malhas 3D matematicamente fechadas e zero gambiarra.

---

## 1. Para que serve este projeto (em termos simples)

Este projeto é um **sistema automatizado de engenharia de maquetes arquitetônicas para impressão 3D**, operado diretamente pelo chat com o agente.

O usuário fornece:
1. Um arquivo **`.ifc`** de um prédio ou casa (vindo do Revit, ArchiCAD, QiBuilder, etc.).
2. **Imagens renderizadas** do prédio (opcionais, usadas para conferir detalhes visuais, texturas e cores).
3. A **escala** ou **altura final desejada** (por exemplo: *"quero esse prédio de 8 andares com 80 cm de altura"*).

O sistema devolve:
* Arquivos **`.3mf` multi-mesa prontos para abrir no Bambu Studio** (já distribuídos para a área da Bambu Lab A1 e, quando solicitado, com detalhes difíceis de pintar atribuídos à AMS).
* Arquivos **`.stl` individuais** de cada peça (útil caso precise reimprimir apenas 1 peça).
* **Imagens de pré-visualização** da maquete montada, explodida e de cada mesa de impressão (para aprovação antes de gastar filamento).
* **Guia de Montagem + Lista de Corte do Acetato Fosco + Guia de Pintura/AMS**, com numeração correspondente ao código gravado na parte interna de cada peça.

---

## 2. Parâmetros Físicos Padrão (Calibrados para Bambu Lab A1)

Todos os valores abaixo ficam centralizados em `src/config.py` e podem ser ajustados por projeto:

| Parâmetro | Valor Padrão | Motivo (em termos simples) |
| :--- | :--- | :--- |
| **Impressora** | Bambu Lab A1 + AMS Lite | Mesa de `256 × 256 × 256 mm` (tipo *bed-slinger*, onde a mesa se move) |
| **Área útil segura por peça** | `240 × 240 mm` | Deixa folga para *brim* (aba de aderência) e evita bater nas bordas |
| **Bico / Material padrão** | `0,4 mm` / PLA | Melhor equilíbrio entre resistência, velocidade e fidelidade dimensional |
| **Espessura mínima de fachada** | `2,8 mm` (mínimo absoluto `2,0 mm`) | Bloqueia vazamento de luz do LED e evita empenamento |
| **Espessura mínima de detalhe/moldura** | `0,8 mm` (2 linhas de `0,4 mm`) | Garante que o fatiador não "apague" frisos ou esquadrias finas |
| **Acetato fosco (vidros)** | `0,3 mm` a `0,5 mm` | Fácil de cortar no estilete/tesoura e encaixar por trás das janelas |
| **Rebaixo traseiro p/ acetato** | `0,8 mm` prof. × `2,5 mm` borda | Cria uma "moldura" atrás da janela para colar/encaixar o acetato sem vazar luz |
| **Folga de encaixe (tolerância)** | `0,20 mm` (calibrável via peça-teste) | Permite encaixar peças impressas em PLA no esquadro perfeito antes de colar |
| **Estratégia de cor** | 1 cor base + AMS seletivo | Economiza tempo e filamento; usa AMS só em detalhes chatos de pintar |
| **Montagem e acesso ao LED** | Colada com encaixes + topo/base removível | Firmeza estrutural para maquetes altas (ex: 80 cm) com manutenção fácil do LED |

---

## 3. Engenharia da Maquete: Sistema Híbrido ("Esqueleto + Chapas de Fachada")

Em vez de imprimir um prédio alto em pé (o que causaria vibração na mesa da A1, excesso de suportes e marcas feias de camada), o sistema desmonta o prédio de forma inteligente em **5 famílias de peças**:

```mermaid
flowchart TD
    IFC["Arquivo IFC do Prédio"] --> FILTRO["1. Descarta cômodos internos e móveis<br/>Mantém só a casca externa"]
    RENDERS["Imagens Renderizadas (opcional)"] --> ANALISE["Análise Visual<br/>(Cores, AMS e detalhes ausentes no IFC)"]
    FILTRO --> ESCALA["2. Aplica Escala / Altura Final<br/>(Ex: 80 cm de altura)"]
    ANALISE --> ESCALA
    ESCALA --> HIBRIDO["3. Engenharia Híbrida"]

    HIBRIDO --> CHAPAS["Chapas de Fachada<br/>(Deitadas na mesa, rebaixo p/ acetato,<br/>código gravado no verso)"]
    HIBRIDO --> ANEIS["Anéis Estruturais Internos<br/>(Costelas vazadas + torre p/ LED)"]
    HIBRIDO --> SALIENCIAS["Peças Salientes Separadas<br/>(Sacadas, brises, marquises c/ pinos)"]
    HIBRIDO --> ACESSO["Base Técnica + Topo Removível<br/>(Passagem de fio + acesso ao LED)"]

    CHAPAS --> DIVISOR["4. Corte Inteligente <= 240x240 mm<br/>(Nas linhas naturais + encaixes 0,20 mm)"]
    ANEIS --> DIVISOR
    SALIENCIAS --> DIVISOR
    ACESSO --> DIVISOR

    DIVISOR --> SAIDA["5. Exportação Final<br/>(.3mf multi-mesa Bambu A1 + STLs + Guia)"]
```

### Detalhamento das 5 famílias de peças

1. **Chapas de Fachada (impressas DEITADAS na mesa):**
   * Face externa virada para cima (detalhes, frisos e esquadrias perfeitos, sem suportes).
   * Face interna (encostada na mesa) possui **rebaixo ao redor de cada janela** para encaixe do acetato fosco e **código gravado em baixo-relevo** (ex: `FN-01` = Fachada Norte, Módulo 1).
   * Quando houver detalhe na **AMS** (ex: esquadria preta ou brise amadeirado), ele é gerado como sub-volume separado em cima da chapa, trocando de cor apenas nas camadas finais (quase zero desperdício de filamento).
2. **Anéis Estruturais Internos ("Costelas") + Coluna de LED:**
   * Molduras horizontais vazadas a cada 1 ou 2 andares (economizam muito filamento comparadas a lajes maciças).
   * Possuem **rasgos/pinos de alinhamento** que travam as 4 fachadas exatamente em 90°.
   * O centro fica 100% oco com encaixe para uma **torre/tubo difusor central** onde se enrola ou cola a fita LED, iluminando todas as janelas por igual sem criar "pontos fortes" marcados no acetato.
   * Suporta encaixe opcional de **divisórias bloqueadoras de luz** para simular alguns andares/apartamentos apagados e outros acesos.
3. **Peças Salientes Separadas (Sacadas, Marquises, Brises, Guarda-Corpos):**
   * Elementos que avançam para fora da parede são separados para imprimir **planos (sem suporte)** e encaixar na fachada por pinos/furos. Isso facilita enormemente a pintura antes da montagem final.
4. **Base Técnica (Fundo):**
   * Placa firme de apoio do prédio com **canal/cavidade oculta por baixo** para passar o fio da fonte do LED e alojar interruptor/conector sem aparecer.
5. **Topo / Cobertura Removível:**
   * Encaixa no anel superior por batente de precisão (sem precisar colar), permitindo abrir a maquete por cima a qualquer momento para trocar ou consertar a fita LED.

---

## 4. Como funciona o fluxo de trabalho (Chat + Motor Python)

1. **Entrada:** Você coloca o `.ifc` (e renders, se tiver) dentro de `entrada/<nome_do_predio>/` e me avisa aqui no chat qual altura ou escala deseja.
2. **Diagnóstico:** Eu rodo o leitor de IFC, olho os seus renders e te mostro um resumo claro: número de andares, dimensões reais vs dimensões da maquete, quantidade aproximada de mesas na A1, o que será descartado (interior) e o que encontrei nos renders que vale atenção ou AMS.
3. **Calibração (primeira vez):** Geramos uma peça-teste de ~15 minutos para você imprimir na A1 e validar qual folga (`0,15` / `0,20` / `0,25 mm`) e qual profundidade de rebaixo do acetato ficaram perfeitos no seu filamento.
4. **Geração + Pré-visualização:** O motor gera todas as peças, verifica se todas as malhas estão 100% fechadas (*watertight*) e gera imagens de pré-visualização para você aprovar aqui no chat.
5. **Entrega:** Os arquivos `.3mf` (multi-mesa Bambu Studio), `.stl` individuais e o Guia de Montagem + Lista de Corte de Acetato são salvos em `saida/<nome_do_predio>/`.

---

## 5. Estrutura de Pastas do Projeto

```text
Maquete3D/
├── ARQUITETURA.md                # Este plano oficial (nunca alterar sem permissão)
├── historico_de_execucao.md      # Diário de bordo do que já foi feito em cada fase
├── .gitignore                    # Protege arquivos IFC/renders privados de clientes
├── requirements.txt              # Lista das bibliotecas Python usadas pelo motor
├── entrada/                      # [IGNORADO NO GIT] Projetos de entrada (.ifc + renders)
│   └── exemplo_predio/
├── saida/                        # [IGNORADO NO GIT] Arquivos prontos (.3mf, .stl, guias)
│   └── exemplo_predio/
├── src/                          # Motor Python modular (todo comentado em termos leigos)
│   ├── __init__.py
│   ├── config.py                 # Configurações da Bambu A1, PLA, acetato, LED e folgas
│   ├── calibrador.py             # Gera peça-teste de 15 min (folgas + rebaixo de acetato)
│   ├── leitor_ifc.py             # Lê o arquivo .ifc e gera diagnóstico completo do prédio
│   ├── extrator_envoltoria.py    # Separa casca externa, fachadas, janelas e saliências
│   ├── engenharia_maquete.py     # Escala, chapas deitadas, rebaixos, anéis de LED, base/topo
│   ├── divisor_pecas.py          # Corta peças > 240 mm com encaixes e grava código no verso
│   ├── montador_bambu.py         # Organiza mesas da A1, atribui AMS e exporta .3mf e .stl
│   ├── visualizador.py           # Gera imagens PNG da maquete e das mesas para revisão
│   └── gerador_guia.py           # Cria Guia de Montagem, Corte de Acetato e Pintura/AMS
└── testes/                       # Testes automatizados (malhas fechadas, medidas e cortes)
    └── ...
```

> **Segurança e Privacidade:** As pastas `entrada/` e `saida/` ficam no `.gitignore` para que **nenhum arquivo `.ifc` ou render de cliente seja enviado por acidente ao GitHub**. Apenas o código, testes e documentação vão para o repositório.

---

## 6. Tecnologias Open-Source Escolhidas

* **Python 3.11+**: Linguagem principal do motor (simples, rápida de manter e rica em bibliotecas 3D e BIM).
* **IfcOpenShell**: Leitura profissional de arquivos `.ifc` e extração de geometria/andares/propriedades.
* **Manifold3D (`manifold3d`)**: Operações booleanas ultra-rápidas (cortes, furos, encaixes, rebaixos) com garantia matemática de malha 100% fechada para impressão 3D.
* **Trimesh + Shapely + NumPy**: Manipulação de malhas 3D, projeção 2D de fachadas/janelas, medições e validação de geometria.
* **bambu3mf / lib3mf**: Empacotamento de arquivos `.3mf` compatíveis com Bambu Studio (múltiplas mesas e cores AMS).
* **Matplotlib / Pillow**: Geração de pré-visualizações claras das mesas de impressão e plantas de corte de acetato para revisão no chat.

---

## 7. Plano de Execução em Fases (Roadmap)

* **Fase 0 — Fundação e Repositório:** Criar `ARQUITETURA.md`, `historico_de_execucao.md`, `.gitignore`, inicializar Git e conectar ao repositório `Buenobim/Maquete-3D-`.
* **Fase 1 — Ambiente e Calibração Física:** Preparar ambiente Python (virtualenv + bibliotecas), criar `src/config.py` e `src/calibrador.py`, e gerar a **peça-teste de calibração (folgas + rebaixo de acetato)** para testar na Bambu Lab A1.
* **Fase 2 — Leitor de IFC e Diagnóstico do Projeto-Piloto:** Construir `src/leitor_ifc.py` e rodar no primeiro `.ifc` real do usuário (junto com a análise visual dos renders no chat) para validar como o IFC real está modelado.
* **Fase 3 — Extração da Envoltória Externa:** Construir `src/extrator_envoltoria.py` para isolar automaticamente a casca externa (usando propriedade `IsExternal` + detecção geométrica de fallback quando o arquiteto não preencheu os metadados), descartando cômodos internos.
* **Fase 4 — Motor de Engenharia Híbrida:** Construir `src/engenharia_maquete.py` para converter a envoltória na escala desejada em chapas de fachada deitadas com rebaixo de acetato, anéis estruturais com torre de LED, peças salientes separadas, base técnica e cobertura removível.
* **Fase 5 — Divisor Inteligente + Encaixes + Numeração:** Construir `src/divisor_pecas.py` para dividir peças maiores que `240 × 240 mm` nas linhas naturais do prédio, criar encaixes de alinhamento com a folga calibrada e gravar códigos no verso.
* **Fase 6 — Exportador Bambu Studio (`.3mf` + AMS), Pré-visualização e Guias:** Construir `src/montador_bambu.py`, `src/visualizador.py` e `src/gerador_guia.py`.
* **Fase 7 — Testes no Projeto-Piloto e Ajustes Finais:** Rodar o pipeline completo no prédio real, conferir pré-visualizações no chat, validar todas as malhas no Bambu Studio e ajustar detalhes finos.

---

## 8. Regras Inegociáveis do Projeto

1. **Comentários em linguagem leiga:** Todo arquivo de código terá no topo uma explicação clara do que ele faz e, após cada função, uma explicação simples do papel daquela parte.
2. **Validação de malha obrigatória:** Nenhuma peça é entregue sem passar por checagem automática de malha fechada (*watertight*) e dimensões dentro de `240 × 240 mm`.
3. **Respeito ao `ARQUITETURA.md`:** Qualquer mudança de rota precisa de aprovação explícita do usuário e atualização imediata deste arquivo.
4. **Registro contínuo:** Todo avanço de fase é registrado no arquivo `historico_de_execucao.md`.
