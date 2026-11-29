# Histórico de Execução — Maquete3D

Este arquivo registra tudo o que já foi decidido e construído no projeto, passo a passo, para que qualquer agente futuro saiba exatamente onde paramos (sempre em conjunto com o `ARQUITETURA.md`).

---

## 28/11/2026 — Fase 0: Pesquisa, Alinhamento e Criação da Arquitetura

### O que foi feito
1. **Verificação da pasta do projeto:** Confirmado que `c:\Users\BrunoBueno\Maquete3D` estava vazia (projeto iniciado do zero).
2. **Pesquisa técnica e de repositórios open-source no GitHub:**
   * Identificadas as bibliotecas-base mais sólidas para construir o motor: `IfcOpenShell` (leitura de IFC), `IFC_BuildingEnvExtractor` e `SDM_Plugin_Print3DModel` (referências de extração de envoltória externa e validação para impressão 3D), `Manifold3D` + `Trimesh` (cortes booleanos com malhas fechadas), `PrintSplitWeb`/`pychop3d` (referência de encaixes) e `bambu3mf` (geração de `.3mf` multi-mesa para Bambu Studio).
3. **Alinhamento de requisitos com o usuário (decisões confirmadas):**
   * **Modo de uso:** Operação direta via chat com o agente + motor Python modular versionado no GitHub (`https://github.com/Buenobim/Maquete-3D-.git`).
   * **Estratégia física:** Sistema Híbrido — chapas de fachada impressas deitadas na placa da Bambu A1 + anéis estruturais internos com passagem de LED + peças salientes separadas + rebaixo traseiro para acetato fosco.
   * **Impressora e materiais:** Bambu Lab A1 + AMS Lite, bico `0,4 mm`, PLA padrão, acetato fosco (`~0,3–0,5 mm`) para os vidros.
   * **Cores:** Base monocromática (para pintura manual) + uso seletivo da AMS apenas em detalhes difíceis de pintar.
   * **Montagem e manutenção:** Montagem colada com encaixes de alinhamento + topo/base removível para manutenção do LED e passagem de fio.
   * **Projeto-piloto:** O usuário possui um arquivo `.ifc` real para testarmos na prática.
4. **Criação da documentação fundacional:**
   * Criado `ARQUITETURA.md` (Versão 1.0, aguardando revisão e aprovação do usuário).
   * Criado este `historico_de_execucao.md`.

### Próximo passo planejado
* Aguardar aprovação do `ARQUITETURA.md` pelo usuário e o envio/colocação do arquivo `.ifc` piloto (e renders, se houver) em `entrada/`.
* Concluir a Fase 0 (criar `.gitignore`, inicializar Git local e conectar ao repositório `Buenobim/Maquete-3D-`) e iniciar a **Fase 1** (ambiente Python + peça-teste de calibração de folga e acetato).

---

## 28/11/2026 — Conclusão da Fase 0, Fase 1 (Calibração) e Fase 2 (Raio-X do IFC Madalosso)

### O que foi feito
1. **Conclusão da Fase 0 (Repositório e Privacidade):**
   * Criado `.gitignore` protegendo `entrada/`, `saida/`, `.venv/` e arquivos `.ifc`/`.stl`/`.3mf` privados.
   * Criados `requirements.txt` e `README.md`.
   * Repositório Git inicializado na branch `main` e conectado ao remoto `https://github.com/Buenobim/Maquete-3D-.git`.
2. **Fase 1 (Ambiente, Configuração e Peça-Teste de Calibração):**
   * Criado ambiente virtual `.venv` (Python 3.12.7) e instaladas todas as dependências (`ifcopenshell 0.9.0`, `manifold3d 3.5.5`, `trimesh 5.2.2`, `shapely`, `scipy`, `matplotlib`, `pytest`).
   * Criados `src/__init__.py`, `src/config.py` (parâmetros da Bambu Lab A1, PLA, acetato fosco `0,4 mm`, rebaixo `0,8 mm`, folga `0,20 mm`) e `src/calibrador.py`.
   * Gerada a peça-teste de calibração (`saida/calibracao/calibrador_completo_bambu_a1.stl`, `106 × 52 × 3,6 mm`, 100% fechada/*watertight*) com 3 folgas de teste (`0,15` / `0,20` / `0,25 mm`) + janela vazada `20 × 15 mm` com rebaixo traseiro de `0,8 mm` para acetato fosco + preview `preview_calibrador.png`.
   * Criada suíte de testes iniciais em `testes/test_base.py` — **2/2 testes passaram**.
3. **Fase 2 (Leitor de IFC e Diagnóstico Real — Projeto Piloto Madalosso):**
   * Criado `src/leitor_ifc.py` e copiado o IFC piloto `AFB-26001-LE-ARQ-005-MODELO-R08.ifc` (`65,55 MB`) para `entrada/madalosso/`.
   * **Descobertas importantes no IFC real (Autodesk Revit 2023 PTB, `IFC2X3`, 36.751 geometrias válidas e 0 falhas):**
     * Edificação de grande porte horizontal (Térreo + 2º Pavimento + Barrilete/Platibanda, altura ~`12,7 m`).
     * Dimensão total com cerca/gradil de terreno: `110,3 m × 51,0 m × 12,7 m`; corpo principal da edificação concentrado em aproximadamente `67 m × 31 m`.
     * Presença de **33.180 `IfcMember`** (gradis/ripados/perfis de fachada) e **231 `IfcCurtainWall`** (paredes cortina envidraçadas).
     * `IfcWall` tem 738 marcadas como externas vs. 2.174 internas (grande potencial de economia de filamento), porém `IfcWindow` tem apenas 11 marcadas como externas vs. 126 como internas — confirmando que na **Fase 3** a extração de envoltória precisará combinar metadados + detecção geométrica externa (e filtragem opcional de cercas/muros de divisa).
   * Salvos `saida/madalosso/diagnostico_ifc.json` e `saida/madalosso/diagnostico_visual.png`.

### Próximo passo planejado
* Aguardar o usuário testar a peça de calibração na Bambu A1 (opcional, pode fazer em paralelo) e escolher:
  1. Se quer gerar a maquete de teste só do **edifício principal** ou incluir também a cerca/terreno;
  2. Qual **escala ou tamanho final** deseja para o teste do projeto Madalosso (ex: `1:100`, `1:150` ou `1:200`).
* Iniciar a **Fase 3 (`src/extrator_envoltoria.py`)**: isolar a casca externa real do edifício (incluindo paredes cortina e janelas que tocam o exterior) e descartar os 2.174+ elementos internos.

---

## 28/11/2026 — Conclusão das Fases 3, 4, 5 e 6 (Motor Completo + Projeto-Piloto Madalosso 1:150)

### O que foi feito
1. **Fase 3 — Extrator de Envoltória Externa (`src/extrator_envoltoria.py`):**
   * Filtra cercas, gradis (`GRADIL UPA`), portões de terreno e remove automaticamente **muros finos de divisa** encostados no prédio usando abertura morfológica (`remover_muros_soltos_de_divisa`).
   * Detecta automaticamente grandes pavimentos/volumes por mudança de planta (`Vol 1: Térreo 0,0–7,5 m` e `Vol 2: Pavimento Superior 7,5–10,8 m`).
   * No IFC piloto Madalosso, descartou **1.877 paredes internas**, manteve apenas a casca externa limpa (`85,1 × 31,4 × 10,8 m`), e localizou **58 janelas/portas externas** pela posição geométrica real (contornando a marcação incorreta do Revit).
2. **Fase 4 — Engenharia Híbrida (`src/engenharia_maquete.py`):**
   * Gera todas as 5 famílias de peças do Sistema Híbrido a partir de qualquer escala (`--escala`) ou altura final desejada (`--altura-cm`, ex: 80 cm):
     * **Chapas de fachada deitadas na mesa** (`2,8 mm`, janelas vazadas, rebaixo traseiro de `0,8 mm` p/ acetato fosco, moldura/esquadria externa opcional para o Slot 2 da AMS, pinos de alinhamento e código gravado em baixo-relevo no verso).
     * **Anéis estruturais internos ("costelas")** vazados com suporte central de LED (`polylabel`) + travessas.
     * **Torre central de LED** empilhável para enrolar fita LED em espiral.
     * **Base técnica oca** com canaleta de encaixe para as fachadas e canal traseiro escondido para o fio do LED.
     * **Coberturas**: laje intermediária vazada no encaixe do pavimento superior + **tampa superior removível** com batente interno de `3 mm` para manutenção do LED.
3. **Fase 5 — Divisor Inteligente com Encaixes (`src/divisor_pecas.py`):**
   * Divide automaticamente peças > `228 mm` nos eixos X e Y **desviando das janelas** tanto na horizontal quanto na vertical.
   * Insere encaixes tipo **rabo-de-andorinha (dovetail)** com folga calibrada (`0,20 mm`) apenas onde há material real, mantendo 100% das malhas fechadas (*watertight*).
   * Inclui gerador vetorial de texto 3D em baixo-relevo para identificação no verso de cada chapa.
4. **Fase 6 — Exportador Bambu Lab A1, Pré-visualizações e Guia (`src/montador_bambu.py`, `src/visualizador.py`, `src/gerador_guia.py`, `src/pipeline.py`):**
   * Valida automaticamente todas as malhas (`is_watertight == True` e `<= 240 × 240 mm`).
   * Organiza as peças em mesas de `256 × 256 mm` separando mesas AMS (2 cores) de mesas 1 cor, exporta `.3mf` por mesa + `.stl` individuais, gera `preview_mesas_a1.png`, `preview_3d_montada.png` e `GUIA_DE_MONTAGEM.md` com tabela completa de corte do acetato.
5. **Testes e Validação Real:**
   * Criado `testes/test_engenharia_e_divisor.py` (incluindo simulação completa de um **prédio de 8 andares com 80 cm de altura** na escala `1:30`!).
   * Projeto-piloto **Madalosso na escala 1:150** gerado em `saida/madalosso_1_150/`: `56,8 × 21,0 × 7,2 cm`, **52 peças** (0 inválidas, 0 fora da mesa), **15 mesas `.3mf`** (apenas 2 com AMS), **53 cortes de acetato**, consumo estimado de `~799 g` de PLA.

### Próximo passo planejado (Fase 7)
* Aguardar o usuário abrir um dos `.3mf` no Bambu Studio e imprimir a peça-teste de calibração (`saida/calibracao/calibrador_completo_bambu_a1.stl`) para confirmar a folga ideal no filamento dele.
* Quando o usuário receber o IFC (e renders) do prédio de 8 andares, rodar o pipeline real e adicionar refinamentos visuais específicos (como sacadas/guarda-corpos/brises salientes do prédio).

---

## 29/11/2026 — Apresentação Comercial Interativa + Catálogo Real das 52 Peças + Vista Explodida

### O que foi feito
1. **Visualizações profissionais de apresentação (`src/visualizador.py`):**
   * **Render 3D Dia vs. Noite (`preview_3d_montada.png`):** comparativo lado a lado usando a geometria real do IFC (acabamento arquitetônico de dia vs. efeito noturno com LED quente iluminando as 53 janelas com acetato fosco).
   * **Vista Explodida em 5 camadas (`preview_vista_explodida.png`):** mostra de forma didática para o cliente a engenharia interna do Sistema Híbrido (Base Técnica Oca → Fachadas Térreo com Acetato → Anel Estrutural + Torre de LED → Pavimento Superior → Tampa Removível).
   * **Catálogo Visual Real de Todas as Peças (`preview_catalogo_pecas.png`):** renderiza a geometria 3D real vista de cima de **todas as 52 peças** do projeto (exibindo janelas vazadas, pinos de encaixe, dentes rabo-de-andorinha e esquadrias AMS em destaque escuro).
2. **Apresentação Comercial Auto-Contida para o Cliente (`src/gerador_guia.py`):**
   * Criada `gerar_apresentacao_comercial_html`, gerando `APRESENTACAO_CLIENTE.html` com design de estúdio arquitetônico, **capa fotorrealista de estúdio com LED**, zoom em tela cheia em todas as imagens, opções comerciais de acabamento e botão **"Salvar em PDF / Imprimir"** — tudo embutido em um único arquivo `.html` (Base64) fácil de enviar no WhatsApp ou apresentar na reunião.
3. **Testes automatizados (`testes/test_engenharia_e_divisor.py`):**
   * Estendida a suíte para validar automaticamente a geração da vista explodida, do catálogo visual de peças e da apresentação HTML auto-contida.

---

## 29/11/2026 — Evolução v2.0 (Geometria 3D Real do IFC + Apresentação 100% Fiel ao Prédio Real)

### Por que evoluímos (aprovado pelo usuário)
* O usuário enviou um print real do edifício do IFC e apontou corretamente que a capa v1 (gerada por IA só por texto) não correspondia ao prédio e que a geometria v1 (caixas 2D simplificadas) havia omitido marquises salientes, degraus das platibandas/ACM, claraboias e bloco de barrilete/caixa d'água.
* Com permissão do usuário, o `ARQUITETURA.md` foi atualizado para a **Versão 2.0**.

### O que foi feito
1. **Extrator 3D Real (`extrair_modelo_3d_real` em `src/extrator_envoltoria.py`):**
   * Preserva **100% da geometria 3D real externa do IFC**: paredes externas com todas as aberturas reais nos 2 pavimentos, degraus reais das platibandas e faixas de ACM, bloco do barrilete/caixa d'água, **marquises salientes separadas**, **claraboias de telhado** e **cobertura real em degraus**.
   * Descarta camadas cosméticas (pinturas, rebocos, cerâmicas), cercas/gradis, muros soltos de divisa, rampas de calçada e todo o miolo interno.
2. **Engenharia 3D Real v2 (`gerar_pecas_maquete_3d_real` em `src/engenharia_maquete.py`):**
   * Engrossamento automático na menor dimensão (`>= 1,8–2,0 mm`) para garantir imprimibilidade no bico `0,4 mm` sem perder nenhum detalhe nem vãos de janela.
   * Separação em módulos `<= 240 × 240 mm` com encaixes rabo-de-andorinha (`±0,20 mm`), marquises e claraboias separadas sem suportes, cobertura removível, base técnica oca com passagem escondida de fio e torre central de LED.
3. **Visualizador 3D Real Sombreado (`src/visualizador.py`) + Capa Fiel:**
   * Renderizador isométrico real com iluminação de estúdio e ordenação real por triângulo (`preview_3d_montada.png` Dia Branco Arquitetônico vs. Noite com LED quente nas janelas e claraboias; `preview_vista_explodida.png` real em 5 camadas; `preview_catalogo_pecas.png` com render 3D de todas as peças reais).
   * Capa fotorrealista de estúdio (`capa_conceito_estudio.png`) gerada diretamente a partir do print real do prédio em acabamento **Branco Arquitetônico + Esquadrias Escuras + LED Quente**.
   * Apresentação comercial `APRESENTACAO_CLIENTE.html` atualizada (100% fiel ao prédio real!).

---

## 29/11/2026 — Teste em Prédio Multi-Andares com Pele de Vidro (`Wellness center Sama.ifc`) + Upgrade do Motor v2.0

### O que foi feito
1. **Suporte nativo a prédios modernos de pele de vidro (`src/extrator_envoltoria.py` e `src/engenharia_maquete.py`):**
   * Adicionado suporte a `IfcPlate` (painéis de vidro de fachada cortina — tratados como aberturas iluminadas por LED + cortes de acetato), `IfcMember` (montantes estruturais de fachada cortina), `IfcColumn` (pilares externos) e lajes de pavimento vazadas no miolo central (para a luz da Torre de LED subir livremente entre os andares).
   * Ignorados automaticamente elementos de rua/calçada (`STREET`, `ROAD`) e escadas internas (`LANDING`, `STRINGER`, `STAIR`).
   * Corrigido bug de borda em `identificar_faixas_de_volumes` para arquivos cujo primeiro grupo de cotas tem espessura `< 1 m`.
   * Melhorada a renderização de janelas/vidros em `src/visualizador.py` usando a própria malha 3D real dos painéis de vidro (eliminando serrilhamento em prédios rotacionados ou fachadas inclinadas!).
2. **Validação real no `wellness_center_sama.ifc` (`20,3 MB`, Revit 2021, 3 pavimentos, 12,4 m de altura) na escala `1:100`:**
   * Dimensões finais: **`24,3 × 20,2 × 11,8 cm`**.
   * Resultado: **`7` peças 3D reais** (`CASCA-A/B` com toda a grade da fachada cortina, `MARQ-01` pergolado ripado separado sem suporte, `COB` telhado inclinado removível, `BASE-A/B` oca com encaixe dovetail e `TORRE-LED-1`), **`5` mesas `.3mf`** na Bambu Lab A1, apenas **`~349 g` de PLA**, **`110` cortes de acetato**, **0 peças inválidas**, **0 peças fora da mesa**.
   * Todos os `5/5` testes automatizados continuaram passando.

---

## 29/11/2026 — Visualizador 3D Interativo WebGL + Explosão Total de Todas as Peças (`v2.1`)

### O que foi feito
1. **Posição 3D montada individual (`src/engenharia_maquete.py`):**
   * Cada peça fatiada (`CASCA-A/B/C`, `BASE-A/B/...`, `MARQ-xx`, `CLARA-xx`, `COB-xx`, `TORRE-LED-1`) agora preserva suas coordenadas exatas de montagem (`origem_montada_mm`).
2. **Explosão Total 3D + Arquivos `.stl` Montado e Explodido (`src/visualizador.py`):**
   * Criadas `calcular_explosao_todas_pecas`, `exportar_3d_montado_e_explodido` e `gerar_vista_explodida_total_png`:
     * Exporta `maquete_montada_3d.stl` e `maquete_explodida_3d.stl` (todas as peças separadas em X, Y e Z, pronto para abrir no Windows 3D Viewer ou Bambu Studio!).
     * Atualiza `preview_vista_explodida.png` mostrando todas as peças individuais separadas e etiquetadas com seu código.
3. **Visualizador 3D Interativo WebGL 100% Offline na Apresentação (`src/gerador_guia.py`):**
   * Embutido dentro de `APRESENTACAO_CLIENTE.html` um visualizador WebGL acelerado por GPU sem nenhuma dependência externa (funciona offline no PC e celular!):
     * Arrastar para girar 360° e scroll para zoom;
     * Slider **"Explodir Peças (0% → 100%)"** + botão **"Animar Explosão"**;
     * Botão **"Modo Noite (LED)"**, **"Branco Arquitetônico / Cores por Peça"** e chips individuais para ocultar/mostrar qualquer peça (ex: abrir a cobertura para espiar a torre de LED por dentro!).
4. **Atualizados os dois projetos reais:** `saida/wellness_1_100/` e `saida/madalosso_1_150/`.

---

## 29/11/2026 — Correção de Fidelidade 100% (`v2.2`): Telhados em Degrau, Terraços Fechados e Grades/Guarda-Corpos (`IfcRailing`)

### O que foi corrigido após inspeção visual das 4 setas apontadas pelo usuário
1. **Telhados e Terraços Expostos 100% Fechados (`src/extrator_envoltoria.py` e `src/engenharia_maquete.py`):**
   * Toda laje/telhado elevada que possui área exposta a céu aberto (sem outra laje cobrindo acima) agora é mantida **100% fechada e fiel** (recuperando o telhado da ala esquerda e o terraço completo do 3º andar no `Wellness center Sama`).
   * Adicionado fallback `_extrudar_laje_por_topo_2d` (em vez de `convex_hull`) para preservar perfeitamente recortes em L/U/chanfro de lajes do Revit sem nunca deformá-las.
   * Restringida detecção de marquises apenas a elementos horizontais (`dz <= 1,2 m`), eliminando escadas/rampas falsas.
2. **Grades e Guarda-Corpos Externos (`IfcRailing`):**
   * Incluídos guarda-corpos horizontais externos de terraço e sacada como família dedicada `GRADE` com `_converter_grade_para_manifold` reforçando cada barra fina para `>= 1,15 mm` (imprimível com firmeza no bico `0,4 mm` e destacável em grafite escuro!).
3. **Estudo do repositório `SionStudyHub/sion-pet-idealizer`:**
   * Analisadas as boas práticas de workflow de IA 3D (`CLAUDE.md` / `tools/compare_grids.py` — inspeção visual de 4 vistas, checagem de bloqueadores reais e reparo de malha) para evoluir ainda mais nosso fluxo de conferência visual.
4. **Revalidação no `Wellness center Sama` (`1:100`):**
   * `8` peças 3D reais (`CASCA-A/B`, `GRADE`, `COB-A/B`, `BASE-A/B`, `TORRE-LED-1`), `7` mesas `.3mf`, `~418 g` PLA, **0 peças inválidas**, **0 peças fora da mesa**, nova capa fotorrealista 100% fiel e **5/5 testes passando**.

---

## 29/11/2026 — Engenharia Zero-Sobreposição (`v2.3`) + Inspetor Matemático de Colisão + Auditoria 4 Vistas

### O que foi feito (combinando o feedback do usuário + técnicas do `sion-pet-idealizer`)
1. **Corte Booleano de Hierarquia Física — Zero Sobreposição (`src/engenharia_maquete.py`):**
   * Garantido que **nenhuma peça invade outra na posição montada**, seguindo a hierarquia física real de montagem:
     * `BASE` apara sobras inferiores da `CASCA`;
     * `COBERTURA / LAJES (COB)` **se sobressaem lisas e contínuas** e **aparam pilares e paredes da `CASCA`** rente às faces inferior/superior da laje (eliminando 100% os pilares varando o telhado!);
     * `CASCA + COB` aparam `GRADES`, `MARQUISES`, `CLARABOIAS` e a `TORRE-LED-1`.
2. **Inspetor Matemático de Colisão (`verificar_colisoes_entre_pecas` em `src/montador_bambu.py`):**
   * Inspirado no relatório de clipping/clearance do `sion-pet-idealizer` (`fit_avatar_mesh.py`), testa a interseção booleana 3D (`^`) entre **todos os pares de peças** na posição montada e reporta `colisoes_entre_pecas` e `volume_sobreposicao_mm3` no `resumo_maquete.json`.
3. **Auditoria Visual de 4 Vistas (`gerar_auditoria_4_vistas` em `src/visualizador.py`):**
   * Inspirada no `compare_grids.py` do `sion-pet-idealizer`, gera automaticamente `preview_4_vistas_auditoria.png` (Frente, Trás, Esquerda, Direita) com o selo de aprovação de sobreposição `0,0 mm³`.

---

## 29/11/2026 — Fidelidade Arquitetônica Total ao IFC (`v2.4`): Todos os Andares, Pisos Intermediários, Esquadrias e Portas 3D Reais

### O que foi evoluído após o comparativo lado a lado com o IFC feito pelo usuário
1. **Contornos Externos por Pavimento Real (`_calcular_contornos_por_pavimento` em `src/extrator_envoltoria.py`):**
   * Em vez de dividir o prédio em apenas 2 faixas fixas, o extrator agora lê os níveis reais (`IfcBuildingStorey`) de **cada andar separadamente** e mapeia toda `IfcCurtainWall` aos seus montantes (`IfcMember`) e vidros (`IfcPlate`).
   * Resultado: **100% da pele de vidro e esquadrias do 3º andar recuado** (antes descartadas pelo contorno do 2º andar) passaram a ser extraídas com precisão cirúrgica!
2. **Laje de Piso Intermediário Contínua e Vazada pelo Contorno Exato (`PISO`):**
   * Corrigido o vazamento de lajes intermediárias: em vez de subtrair uma caixa reta (que cortava a borda de fachada em prédios inclinados ou em L), o miolo agora é vazado pelo **polígono 2D exato da própria laje** intersectado com o núcleo coberto do térreo (`_extrair_poligono_topo_2d`).
   * Promovida a peça dedicada `PISO` (impressa plana sem suporte!) com hierarquia de **zero sobreposição (`0,0 mm³`)** sobre `CASCA`.
3. **Portas e Esquadrias de Janelas 3D Reais (`PORTA-xx` e `JAN-xx`):**
   * Identificação cirúrgica pela parede hospedeira real no IFC (`FillsVoids -> IfcOpeningElement -> IfcWall`), separando automaticamente pelos materiais do IFC o que é **opaco** (batente, moldura, pinázios/quadriculados, folha de porta dupla) do que é **vidro transparente** (acetato fosco + LED).
   * Conversão de malha por componentes conectados em SciPy puro (`_separar_componentes_malha`, sem depender de `networkx`), com cada porta e janela apoiada direto em `Z = 0` na mesa da Bambu A1 (zero peças flutuando no ar!) e aparada em passagem única ultrarrápida com folga real de encaixe (`0,0 mm³` de colisão).
4. **Coberturas Separadas por Nível (`COB-01`, `COB-02`, ...):**
   * Cada degrau/nível de terraço ou telhado agora gera sua própria peça plana apoiada na mesa (`Z = 0`), eliminando a necessidade de suportes sob telhados elevados!
5. **Validação Completa (`Wellness Center Sama 1:100` e `Madalosso 1:150` + `pytest`):**
   * `Wellness Center Sama 1:100`: `20` peças (`CASCA-A/B`, `PISO-A/B`, `COB-01-A/B`, `COB-02`, `GRADE`, `PORTA-01..07`, `JAN-01..02`, `BASE-A/B`, `TORRE-LED-1`), `10` mesas Bambu A1, `426,7 g` PLA, `137` cortes de acetato, **0 peças inválidas**, **0 peças fora da mesa**, **`0,0 mm³` de sobreposição**.
   * `Madalosso 1:150`: `40` peças (incluindo portas e janelas 3D reais, marquises, claraboias, coberturas por nível, base e LED), `11` mesas Bambu A1, `522,9 g` PLA, `77` cortes de acetato, **0 peças inválidas**, **0 peças fora da mesa**, **`0,0 mm³` de sobreposição**.
   * **5/5 testes automatizados (`pytest`) passando.**

---

## 29/11/2026 — Evolução v3.0 (Aprovada pelo Usuário): Modo 2 — Maquete de Pavimentos Empilháveis com Interior Completo (`--com-interior`)

### O que foi feito (com atualização aprovada do `ARQUITETURA.md` para v3.0)
1. **Atualização oficial do `ARQUITETURA.md` (v3.0):**
   * Documentados oficialmente os dois modos de produção do motor: **Modo 1** (Casca Oca Iluminada com LED) e **Modo 2** (`--com-interior` — Pavimentos Empilháveis com Interior Completo).
2. **Extrator Completo com Interior (`extrair_modelo_3d_completo_com_interior` em `src/extrator_envoltoria.py`):**
   * Extrai **100% da arquitetura interna e externa** (paredes internas, banheiros, escadas `IfcStairFlight`, patamares, rampa `IfcRamp`, corrimãos, fachadas-cortina, portas internas e externas, janelas e quadriculados `Muntin Pattern_2x2`) + **mobiliário e equipamentos reais** (`IfcFurnishingElement`, `IfcFlowTerminal`, `IfcBuildingElementProxy`: aparelhos de Pilates Cadillac/Reformer/Wunda Chair, esteiras, elípticos, recepção, mesas, cadeiras, vasos e pias).
   * Detecta automaticamente os planos horizontais reais de empilhamento na face inferior de cada laje estrutural.
3. **Engenharia de Bandejas Empilháveis (`_converter_movel_para_manifold` + `gerar_pecas_maquete_com_interior` em `src/engenharia_maquete.py`):**
   * Simplifica sub-componentes curvos muito densos de móveis/louças mantendo a silhueta fiel com espessura mínima imprimível (`>= 0,90 mm`) e malha 100% fechada.
   * Fatia o prédio em bandejas empilháveis independentes (`PAV-01`, `PAV-02`, `PAV-03`, `COB` + `BASE`) com folga vertical de `0,12 mm` entre andares (**`0,0 mm³` de sobreposição comprovado!**) e divisão automática com encaixe rabo-de-andorinha `<= 228 mm`.
4. **Visualização 3D com Vidro Translúcido + Raio-X por Andar (`src/visualizador.py`, `src/gerador_guia.py`, `src/pipeline.py`):**
   * Criada prancha exclusiva `preview_andares_interiores.png` mostrando cada pavimento isolado em perspectiva superior (48°).
   * WebGL interativo agora desenha vidros translúcidos no Modo 2 para enxergar móveis e aparelhos através das fachadas montadas, e explode cada andar verticalmente ao arrastar o controle!
5. **Validação Completa no `Wellness Center Sama` (`1:100`, `--com-interior`):**
   * Saída salva em `saida/wellness_1_100_interior/`: `9` peças (`BASE-A/B`, `PAV-01-A/B`, `PAV-02-A/B`, `PAV-03-A/B`, `COB`), `9` mesas Bambu A1, `579,7 g` PLA, **0 peças inválidas**, **0 peças fora da mesa**, **`0,0 mm³` de sobreposição** e **5/5 testes (`pytest`) passando**.
