# Maquete3D — IFC + Renders para Maquete Profissional na Bambu Lab A1

> **O que é este projeto?**  
> Um motor modular em Python criado para transformar arquivos arquitetônicos **`.ifc`** (BIM) em **maquetes físicas profissionais para impressão 3D** na **Bambu Lab A1 (com AMS Lite)** — usando engenharia híbrida de **chapas de fachada deitadas na mesa + anéis internos vazados para LED + rebaixo para acetato fosco**.

---

## Como funciona (em termos simples)

1. Você coloca o arquivo `.ifc` (e renders, se tiver) dentro de `entrada/<nome_do_projeto>/` *(esta pasta é privada e nunca sobe para o GitHub)*.
2. O sistema analisa o prédio (andares, dimensões reais, paredes externas vs. internas e simulação de escalas).
3. Antes da primeira maquete grande, você imprime a **peça-teste de calibração (~15 min)** para confirmar qual folga de encaixe (`0,15` / `0,20` / `0,25 mm`) e qual rebaixo de acetato ficam perfeitos no seu filamento.
4. O motor gera as peças fatiadas dentro do limite seguro da Bambu A1 (`240 × 240 mm`), prontas em `.3mf` e `.stl`, junto com o guia de montagem e lista de corte de acetato.

---

## Documentação principal

* **`ARQUITETURA.md`** — Plano oficial e regras de engenharia do projeto.
* **`historico_de_execucao.md`** — Diário de bordo com tudo o que já foi concluído em cada fase.
* **`src/`** — Código-fonte modular, todo comentado em linguagem simples.
* **`testes/`** — Testes automatizados de qualidade e integridade das malhas 3D.
