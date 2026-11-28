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
