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

import base64
import json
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


def _imagem_para_base64(caminho: Path | None) -> str | None:
    """Lê uma imagem PNG e converte em texto Base64 para embutir direto dentro do HTML."""
    if caminho is None or not Path(caminho).exists():
        return None
    dados = Path(caminho).read_bytes()
    return "data:image/png;base64," + base64.b64encode(dados).decode("ascii")


# Explicação simples da função acima:
# Transforma cada imagem PNG em um código guardado dentro do próprio arquivo HTML.
# Assim você pode mandar UM ÚNICO arquivo pelo WhatsApp para o cliente e todas as
# imagens abrem perfeitamente no celular ou computador dele sem nada quebrar!


def _montar_bloco_visualizador_webgl(dados_webgl: dict | None) -> tuple[str, str]:
    """
    Gera o HTML + JavaScript WebGL 100% offline para girar a maquete em 360°,
    arrastar o slider de Explosão Total (0% a 100%), animar a montagem, acender
    o LED no Modo Noite e ligar/desligar peças individuais (como abrir o telhado!).
    """
    if not dados_webgl or not dados_webgl.get("pecas"):
        return "", ""

    json_dados = json.dumps(dados_webgl, ensure_ascii=False)

    secao_html = """
    <section class="section" id="secao-3d-interativo">
      <div class="section-tag">Experiência Interativa 3D (Arraste para Girar • Scroll para Zoom)</div>
      <h2>Explore o Modelo 3D Real e Exploda Todas as Peças Ao Vivo</h2>
      <p class="section-desc">
        Este é o <strong>modelo 3D verdadeiro das peças de impressão</strong> rodando em tempo real.
        Arraste o controle abaixo para <strong>explodir todas as peças</strong>, clique em <strong>Modo Noite (LED)</strong>
        ou desligue a <strong>Cobertura</strong> nos botões abaixo para espiar a Torre de LED por dentro!
      </p>
      <div class="viewer3d-wrap">
        <div class="viewer3d-toolbar">
          <div class="slider-box">
            <label for="slider-explode">Explodir Peças: <strong id="lbl-explode">35%</strong></label>
            <input id="slider-explode" type="range" min="0" max="100" value="35" step="1">
          </div>
          <button class="vbtn accent" id="btn-animar" onclick="toggleAnimacao()">▶ Animar Explosão</button>
          <button class="vbtn" id="btn-noite" onclick="toggleNoite()">🌙 Modo Noite (LED)</button>
          <button class="vbtn" id="btn-cores" onclick="toggleCores()">🎨 Branco Arquitetônico</button>
          <button class="vbtn" onclick="resetCamera()">⟲ Resetar Câmera</button>
        </div>
        <canvas id="canvas-3d"></canvas>
        <div class="viewer3d-chips" id="chips-pecas"></div>
      </div>
    </section>
    """

    script_js = f"""
  <script>
    (function iniciarVisualizador3D() {{
      const DADOS_3D = {json_dados};
      const canvas = document.getElementById('canvas-3d');
      if (!canvas) return;
      const gl = canvas.getContext('webgl', {{ antialias: true, alpha: false, preserveDrawingBuffer: true }});
      if (!gl) {{
        canvas.outerHTML = '<div style="padding:24px;color:#94a3b8;text-align:center;">Seu navegador não ativou WebGL — use as imagens em alta resolução abaixo ou abra o arquivo maquete_explodida_3d.stl.</div>';
        return;
      }}

      const vsSrc = `
        attribute vec3 aPos;
        attribute vec3 aNrm;
        uniform mat4 uMVP;
        uniform vec3 uOffset;
        varying vec3 vNrm;
        void main() {{
          vNrm = aNrm;
          gl_Position = uMVP * vec4(aPos + uOffset, 1.0);
        }}
      `;
      const fsSrc = `
        precision mediump float;
        varying vec3 vNrm;
        uniform vec3 uColor;
        uniform float uEmissive;
        uniform float uAlpha;
        void main() {{
          vec3 n = normalize(vNrm);
          vec3 l1 = normalize(vec3(0.45, -0.60, 0.72));
          vec3 l2 = normalize(vec3(-0.55, 0.45, 0.50));
          float diff = 0.44 + 0.44 * abs(dot(n, l1)) + 0.14 * abs(dot(n, l2));
          float lit = mix(clamp(diff, 0.32, 1.0), 1.0, uEmissive);
          gl_FragColor = vec4(uColor * lit, uAlpha);
        }}
      `;

      function compilar(type, src) {{
        const s = gl.createShader(type);
        gl.shaderSource(s, src);
        gl.compileShader(s);
        return s;
      }}
      const prog = gl.createProgram();
      gl.attachShader(prog, compilar(gl.VERTEX_SHADER, vsSrc));
      gl.attachShader(prog, compilar(gl.FRAGMENT_SHADER, fsSrc));
      gl.linkProgram(prog);
      gl.useProgram(prog);

      const locPos = gl.getAttribLocation(prog, 'aPos');
      const locNrm = gl.getAttribLocation(prog, 'aNrm');
      const locMVP = gl.getUniformLocation(prog, 'uMVP');
      const locOff = gl.getUniformLocation(prog, 'uOffset');
      const locCol = gl.getUniformLocation(prog, 'uColor');
      const locEmi = gl.getUniformLocation(prog, 'uEmissive');
      const locAlp = gl.getUniformLocation(prog, 'uAlpha');

      function b64ParaF32(b64) {{
        const bin = atob(b64);
        const bytes = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        return new Float32Array(bytes.buffer);
      }}

      const buffersPecas = DADOS_3D.pecas.map(p => {{
        const bufP = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, bufP);
        gl.bufferData(gl.ARRAY_BUFFER, b64ParaF32(p.pos_b64), gl.STATIC_DRAW);

        const bufN = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, bufN);
        gl.bufferData(gl.ARRAY_BUFFER, b64ParaF32(p.nrm_b64), gl.STATIC_DRAW);

        return {{
          codigo: p.codigo,
          categoria: p.categoria,
          dimensoes: p.dimensoes,
          corCat: p.cor_cat,
          explode: p.explode,
          numVerts: p.num_verts,
          bufP, bufN,
          visivel: true
        }};
      }});

      // Cria botões clicáveis para ligar/desligar cada peça no 3D!
      const chipsDiv = document.getElementById('chips-pecas');
      buffersPecas.forEach((bp, idx) => {{
        const btn = document.createElement('button');
        btn.className = 'chip ativo';
        btn.title = bp.dimensoes + ' — Clique para ocultar/mostrar';
        btn.innerHTML = '<span class="dot" style="background:rgb(' +
          Math.round(bp.corCat[0]*255) + ',' + Math.round(bp.corCat[1]*255) + ',' + Math.round(bp.corCat[2]*255) +
          ')"></span>' + bp.codigo;
        btn.onclick = () => {{
          bp.visivel = !bp.visivel;
          btn.classList.toggle('ativo', bp.visivel);
          desenhar();
        }};
        chipsDiv.appendChild(btn);
      }});

      // Estado da câmera orbital e controles
      let azim = -0.92;
      let elev = 0.44;
      let dist = DADOS_3D.raio * 3.1;
      let explodeFator = 0.35;
      let modoNoite = false;
      let modoBranco = false;
      let animando = false;
      let animDir = 1;

      function mat4Mul(a, b) {{
        const o = new Float32Array(16);
        for (let c = 0; c < 4; c++) {{
          for (let r = 0; r < 4; r++) {{
            o[c*4+r] = a[r]*b[c*4] + a[4+r]*b[c*4+1] + a[8+r]*b[c*4+2] + a[12+r]*b[c*4+3];
          }}
        }}
        return o;
      }}

      function mat4Perspective(fovRad, aspect, near, far) {{
        const f = 1.0 / Math.tan(fovRad / 2);
        const nf = 1 / (near - far);
        return new Float32Array([
          f/aspect, 0, 0, 0,
          0, f, 0, 0,
          0, 0, (far+near)*nf, -1,
          0, 0, 2*far*near*nf, 0
        ]);
      }}

      function mat4LookAt(eye, target, up) {{
        let zx = eye[0]-target[0], zy = eye[1]-target[1], zz = eye[2]-target[2];
        let rl = 1 / Math.hypot(zx, zy, zz); zx *= rl; zy *= rl; zz *= rl;
        let xx = up[1]*zz - up[2]*zy, xy = up[2]*zx - up[0]*zz, xz = up[0]*zy - up[1]*zx;
        rl = 1 / Math.hypot(xx, xy, xz); xx *= rl; xy *= rl; xz *= rl;
        let yx = zy*xz - zz*xy, yy = zz*xx - zx*xz, yz = zx*xy - zy*xx;
        return new Float32Array([
          xx, yx, zx, 0,
          xy, yy, zy, 0,
          xz, yz, zz, 0,
          -(xx*eye[0]+xy*eye[1]+xz*eye[2]),
          -(yx*eye[0]+yy*eye[1]+yz*eye[2]),
          -(zx*eye[0]+zy*eye[1]+zz*eye[2]),
          1
        ]);
      }}

      function redimensionar() {{
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        const w = canvas.clientWidth;
        const h = canvas.clientHeight;
        if (canvas.width !== Math.round(w*dpr) || canvas.height !== Math.round(h*dpr)) {{
          canvas.width = Math.round(w*dpr);
          canvas.height = Math.round(h*dpr);
        }}
        gl.viewport(0, 0, canvas.width, canvas.height);
      }}

      function desenhar() {{
        redimensionar();
        if (modoNoite) gl.clearColor(0.035, 0.055, 0.11, 1.0);
        else gl.clearColor(0.92, 0.945, 0.975, 1.0);
        gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
        gl.enable(gl.DEPTH_TEST);

        const ex = dist * Math.cos(elev) * Math.cos(azim);
        const ey = dist * Math.cos(elev) * Math.sin(azim);
        const ez = dist * Math.sin(elev);
        const proj = mat4Perspective(0.62, canvas.width / Math.max(canvas.height, 1), 1.0, DADOS_3D.raio * 30.0);
        const view = mat4LookAt([ex, ey, ez], [0, 0, DADOS_3D.raio * 0.12 * explodeFator], [0, 0, 1]);
        const mvp = mat4Mul(proj, view);
        gl.uniformMatrix4fv(locMVP, false, mvp);

        gl.enableVertexAttribArray(locPos);
        gl.enableVertexAttribArray(locNrm);

        for (const bp of buffersPecas) {{
          if (!bp.visivel) continue;
          // No modo com interior, oculta vidros quando explodido (>8%) e usa vidro translúcido montado para enxergar dentro!
          const ehVidroInt = (bp.categoria === 'vidro' && DADOS_3D.com_interior);
          if (bp.categoria === 'vidro' && explodeFator > (DADOS_3D.com_interior ? 0.08 : 0.15)) continue;

          gl.bindBuffer(gl.ARRAY_BUFFER, bp.bufP);
          gl.vertexAttribPointer(locPos, 3, gl.FLOAT, false, 0, 0);
          gl.bindBuffer(gl.ARRAY_BUFFER, bp.bufN);
          gl.vertexAttribPointer(locNrm, 3, gl.FLOAT, false, 0, 0);

          gl.uniform3f(locOff, bp.explode[0]*explodeFator, bp.explode[1]*explodeFator, bp.explode[2]*explodeFator);

          let cor = bp.corCat;
          let emi = 0.0;
          let alpha = 1.0;
          if (ehVidroInt) {{
            cor = modoNoite ? [1.0, 0.85, 0.34] : [0.55, 0.82, 0.96];
            emi = modoNoite ? 0.65 : 0.35;
            alpha = 0.24;
          }} else if (bp.categoria === 'vidro') {{
            cor = modoNoite ? [1.0, 0.85, 0.34] : [0.18, 0.22, 0.29];
            emi = modoNoite ? 0.95 : 0.15;
          }} else if (bp.categoria === 'claraboia' && modoNoite) {{
            cor = [1.0, 0.86, 0.38];
            emi = 0.85;
          }} else if (modoNoite) {{
            cor = [bp.corCat[0]*0.34, bp.corCat[1]*0.36, bp.corCat[2]*0.42];
          }} else if (modoBranco) {{
            if (bp.categoria === 'base') cor = [0.87, 0.89, 0.92];
            else if (bp.categoria === 'led') cor = [0.98, 0.56, 0.24];
            else if (bp.categoria === 'grade' || bp.categoria === 'esquadria') cor = [0.25, 0.28, 0.33];
            else if (bp.categoria === 'piso') cor = [0.80, 0.83, 0.87];
            else cor = [0.97, 0.97, 0.96];
          }}

          if (alpha < 0.99) {{
            gl.enable(gl.BLEND);
            gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
            gl.depthMask(false);
          }} else {{
            gl.disable(gl.BLEND);
            gl.depthMask(true);
          }}
          gl.uniform3f(locCol, cor[0], cor[1], cor[2]);
          gl.uniform1f(locEmi, emi);
          gl.uniform1f(locAlp, alpha);
          gl.drawArrays(gl.TRIANGLES, 0, bp.numVerts);
        }}
        gl.depthMask(true);
        gl.disable(gl.BLEND);
      }}

      // Interação Mouse + Touch (girar 360° e zoom)
      let arrastando = false, lastX = 0, lastY = 0;
      canvas.addEventListener('pointerdown', e => {{
        arrastando = true; lastX = e.clientX; lastY = e.clientY;
        canvas.setPointerCapture(e.pointerId);
      }});
      canvas.addEventListener('pointermove', e => {{
        if (!arrastando) return;
        const dx = e.clientX - lastX, dy = e.clientY - lastY;
        lastX = e.clientX; lastY = e.clientY;
        azim -= dx * 0.008;
        elev = Math.max(-0.25, Math.min(1.45, elev + dy * 0.008));
        desenhar();
      }});
      canvas.addEventListener('pointerup', () => {{ arrastando = false; }});
      canvas.addEventListener('wheel', e => {{
        e.preventDefault();
        dist = Math.max(DADOS_3D.raio * 1.1, Math.min(DADOS_3D.raio * 8.0, dist * (1 + e.deltaY * 0.001)));
        desenhar();
      }}, {{ passive: false }});

      const slider = document.getElementById('slider-explode');
      const lbl = document.getElementById('lbl-explode');
      slider.addEventListener('input', () => {{
        animando = false;
        document.getElementById('btn-animar').textContent = '▶ Animar Explosão';
        explodeFator = parseFloat(slider.value) / 100.0;
        lbl.textContent = slider.value + '%';
        desenhar();
      }});

      window.toggleNoite = () => {{
        modoNoite = !modoNoite;
        document.getElementById('btn-noite').textContent = modoNoite ? '☀ Modo Dia' : '🌙 Modo Noite (LED)';
        desenhar();
      }};
      window.toggleCores = () => {{
        modoBranco = !modoBranco;
        document.getElementById('btn-cores').textContent = modoBranco ? '🎨 Cores por Peça' : '🎨 Branco Arquitetônico';
        desenhar();
      }};
      window.resetCamera = () => {{
        azim = -0.92; elev = 0.44; dist = DADOS_3D.raio * 3.1;
        desenhar();
      }};
      window.toggleAnimacao = () => {{
        animando = !animando;
        document.getElementById('btn-animar').textContent = animando ? '⏸ Pausar Animação' : '▶ Animar Explosão';
        if (animando) loopAnim();
      }};

      function loopAnim() {{
        if (!animando) return;
        explodeFator += 0.008 * animDir;
        if (explodeFator >= 1.0) {{ explodeFator = 1.0; animDir = -1; }}
        if (explodeFator <= 0.0) {{ explodeFator = 0.0; animDir = 1; }}
        azim += 0.004;
        const pct = Math.round(explodeFator * 100);
        slider.value = pct;
        lbl.textContent = pct + '%';
        desenhar();
        requestAnimationFrame(loopAnim);
      }}

      window.addEventListener('resize', desenhar);
      desenhar();
    }})();
  </script>
    """
    return secao_html, script_js


# Explicação simples da função acima:
# Constrói um visualizador 3D interativo em WebGL (acelerado pela placa de vídeo,
# 100% offline!) onde o cliente gira a maquete com o mouse, arrasta a barra para
# explodir TODAS as peças ao vivo, acende o LED e liga/desliga qualquer peça!


def gerar_apresentacao_comercial_html(
    projeto: ProjetoMaquetePronto,
    resumo_exportacao: dict,
    imagens: dict[str, Path | None],
    caminho_html: Path,
    nome_exibicao: str | None = None,
    dados_webgl: dict | None = None,
) -> Path:
    """
    Gera uma apresentação comercial de alto impacto em HTML auto-contido (pronta
    para mostrar ao cliente, mandar no WhatsApp ou exportar em PDF com 1 clique)
    mostrando a capa de estúdio, render Dia vs. Noite, vista explodida interna,
    catálogo visual de TODAS as peças reais e plano de impressão na Bambu A1.
    """
    titulo = nome_exibicao or projeto.nome_projeto
    lx, ly, lz = projeto.dimensoes_maquete_cm
    qtd_pecas = resumo_exportacao["total_pecas"]
    qtd_mesas = resumo_exportacao["total_mesas"]
    qtd_janelas = len(projeto.cortes_acetato)
    peso_g = resumo_exportacao["peso_estimado_pla_g"]

    img_capa = _imagem_para_base64(imagens.get("capa_estudio"))
    img_3d = _imagem_para_base64(imagens.get("preview_3d_montada"))
    img_explodida = _imagem_para_base64(imagens.get("preview_vista_explodida"))
    img_catalogo = _imagem_para_base64(imagens.get("preview_catalogo_pecas"))
    img_envoltoria = _imagem_para_base64(imagens.get("preview_envoltoria"))
    img_mesas = _imagem_para_base64(imagens.get("preview_mesas_a1"))
    secao_3d_html, script_3d_js = _montar_bloco_visualizador_webgl(dados_webgl)

    bloco_capa = ""
    if img_capa:
        bloco_capa = f"""
        <div class="hero-visual">
          <img src="{img_capa}" alt="Simulação de acabamento final em estúdio com LED" onclick="abrirZoom(this.src, this.alt)">
          <div class="hero-caption">Simulação de acabamento arquitetônico final com iluminação interna em LED quente difuso (clique em qualquer imagem para ampliar).</div>
        </div>
        """

    html = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Proposta de Maquete Arquitetônica 3D — {titulo}</title>
  <style>
    :root {{
      --bg: #0b1120;
      --surface: #111827;
      --card: #1e293b;
      --light-bg: #f8fafc;
      --text: #f8fafc;
      --muted: #94a3b8;
      --accent: #f59e0b;
      --accent-soft: rgba(245, 158, 11, 0.14);
      --blue: #38bdf8;
      --border: rgba(148, 163, 184, 0.22);
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.6;
    }}
    .topbar {{
      position: sticky; top: 0; z-index: 50;
      background: rgba(11, 17, 32, 0.92);
      backdrop-filter: blur(10px);
      border-bottom: 1px solid var(--border);
      padding: 14px 28px;
      display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;
    }}
    .brand {{ font-weight: 800; letter-spacing: 0.08em; font-size: 0.9rem; color: var(--accent); text-transform: uppercase; }}
    .btn-pdf {{
      background: linear-gradient(135deg, #f59e0b, #d97706);
      color: #0b1120; border: none; padding: 10px 18px; border-radius: 999px;
      font-weight: 700; font-size: 0.88rem; cursor: pointer;
      box-shadow: 0 6px 20px rgba(245, 158, 11, 0.3);
    }}
    .btn-pdf:hover {{ filter: brightness(1.08); }}
    .container {{ max-width: 1180px; margin: 0 auto; padding: 40px 24px 80px; }}
    .hero {{ text-align: center; padding: 24px 0 36px; }}
    .pill {{
      display: inline-block; padding: 6px 14px; border-radius: 999px;
      background: var(--accent-soft); color: var(--accent);
      border: 1px solid rgba(245, 158, 11, 0.35);
      font-size: 0.8rem; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase;
      margin-bottom: 16px;
    }}
    h1 {{ font-size: clamp(1.9rem, 3.8vw, 3rem); font-weight: 800; line-height: 1.15; margin-bottom: 14px; }}
    .subtitle {{ color: var(--muted); font-size: 1.08rem; max-width: 780px; margin: 0 auto 28px; }}
    .hero-visual {{
      border-radius: 18px; overflow: hidden; border: 1px solid var(--border);
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55); background: #000;
    }}
    .hero-visual img {{ width: 100%; display: block; cursor: zoom-in; }}
    .hero-caption {{ padding: 12px 18px; font-size: 0.84rem; color: var(--muted); background: #0f172a; text-align: center; }}

    .kpis {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
      gap: 16px; margin: 34px 0 46px;
    }}
    .kpi {{
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 14px; padding: 20px; text-align: center;
    }}
    .kpi-val {{ font-size: 1.75rem; font-weight: 800; color: var(--accent); line-height: 1.1; }}
    .kpi-lbl {{ font-size: 0.84rem; color: var(--muted); margin-top: 6px; }}

    .section {{ margin-top: 54px; page-break-inside: avoid; }}
    .section-tag {{ color: var(--blue); font-size: 0.78rem; font-weight: 700; letter-spacing: 0.1em; text-transform: uppercase; }}
    h2 {{ font-size: 1.65rem; font-weight: 800; margin: 6px 0 10px; }}
    .section-desc {{ color: var(--muted); max-width: 860px; margin-bottom: 22px; }}

    .features {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 18px;
    }}
    .feat {{
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 14px; padding: 22px;
    }}
    .feat h3 {{ font-size: 1.02rem; margin-bottom: 8px; color: #fff; }}
    .feat p {{ font-size: 0.9rem; color: var(--muted); }}

    .frame {{
      background: #ffffff; border-radius: 16px; padding: 12px;
      border: 1px solid var(--border); box-shadow: 0 18px 45px rgba(0, 0, 0, 0.35);
    }}
    .frame.dark {{ background: #0f172a; }}
    .frame img {{ width: 100%; border-radius: 10px; display: block; cursor: zoom-in; }}

    /* Visualizador 3D Interativo WebGL */
    .viewer3d-wrap {{
      background: var(--surface); border: 1px solid var(--border);
      border-radius: 18px; overflow: hidden; box-shadow: 0 22px 55px rgba(0, 0, 0, 0.45);
    }}
    .viewer3d-toolbar {{
      display: flex; flex-wrap: wrap; align-items: center; gap: 10px;
      padding: 14px 18px; background: #0f172a; border-bottom: 1px solid var(--border);
    }}
    .slider-box {{
      display: flex; align-items: center; gap: 10px; flex: 1 1 240px;
      font-size: 0.88rem; color: #e2e8f0;
    }}
    .slider-box input[type="range"] {{ flex: 1; accent-color: var(--accent); cursor: pointer; }}
    .vbtn {{
      background: #1e293b; color: #f8fafc; border: 1px solid var(--border);
      padding: 8px 14px; border-radius: 999px; font-size: 0.82rem; font-weight: 700; cursor: pointer;
    }}
    .vbtn:hover {{ background: #334155; }}
    .vbtn.accent {{ background: var(--accent); color: #0b1120; border-color: var(--accent); }}
    #canvas-3d {{ width: 100%; height: 520px; display: block; cursor: grab; touch-action: none; }}
    #canvas-3d:active {{ cursor: grabbing; }}
    .viewer3d-chips {{
      display: flex; flex-wrap: wrap; gap: 8px; padding: 14px 18px;
      background: #0f172a; border-top: 1px solid var(--border);
    }}
    .chip {{
      display: inline-flex; align-items: center; gap: 6px;
      background: #1e293b; color: #64748b; border: 1px solid var(--border);
      border-radius: 999px; padding: 5px 11px; font-size: 0.78rem; font-weight: 700; cursor: pointer;
      opacity: 0.55;
    }}
    .chip.ativo {{ color: #f8fafc; opacity: 1; border-color: rgba(245, 158, 11, 0.5); }}
    .chip .dot {{ width: 9px; height: 9px; border-radius: 50%; display: inline-block; }}

    .options {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 18px; margin-top: 18px;
    }}
    .opt {{
      background: var(--surface); border: 1px solid var(--border); border-radius: 16px; padding: 24px;
    }}
    .opt.featured {{
      border-color: var(--accent);
      background: linear-gradient(180deg, rgba(245, 158, 11, 0.12), var(--surface) 60%);
    }}
    .opt h3 {{ font-size: 1.1rem; margin-bottom: 8px; }}
    .opt ul {{ list-style: none; margin-top: 10px; }}
    .opt li {{ font-size: 0.9rem; color: #cbd5e1; padding: 5px 0; border-bottom: 1px solid rgba(148,163,184,0.12); }}
    .opt li:last-child {{ border-bottom: none; }}

    .footer {{
      margin-top: 60px; padding-top: 24px; border-top: 1px solid var(--border);
      text-align: center; color: var(--muted); font-size: 0.85rem;
    }}

    /* Lightbox (ampliar imagem em tela cheia ao clicar) */
    #lightbox {{
      display: none; position: fixed; inset: 0; z-index: 999;
      background: rgba(2, 6, 23, 0.94); padding: 24px;
      flex-direction: column; align-items: center; justify-content: center;
    }}
    #lightbox img {{ max-width: 96vw; max-height: 86vh; border-radius: 10px; box-shadow: 0 20px 60px #000; }}
    #lightbox p {{ color: #e2e8f0; margin-top: 12px; font-size: 0.92rem; }}
    #lightbox .fechar {{
      position: fixed; top: 18px; right: 24px; background: #f59e0b; color: #0b1120;
      border: none; border-radius: 999px; padding: 8px 16px; font-weight: 800; cursor: pointer;
    }}

    @media print {{
      body {{ background: #ffffff; color: #0f172a; }}
      .topbar {{ display: none; }}
      .kpi, .feat, .opt {{ background: #f8fafc; border-color: #cbd5e1; color: #0f172a; }}
      .kpi-lbl, .subtitle, .section-desc, .feat p, .opt li, .footer {{ color: #334155; }}
      .feat h3 {{ color: #0f172a; }}
      .section {{ page-break-before: auto; }}
    }}
  </style>
</head>
<body>
  <div class="topbar">
    <div class="brand">Apresentação Técnica & Comercial • Maquete Arquitetônica 3D</div>
    <button class="btn-pdf" onclick="window.print()">Salvar em PDF / Imprimir</button>
  </div>

  <div class="container">
    <section class="hero">
      <div class="pill">Engenharia BIM / IFC → Impressão 3D de Alta Precisão</div>
      <h1>Maquete Arquitetônica Iluminada<br>{titulo}</h1>
      <p class="subtitle">
        Produzida diretamente a partir do arquivo <strong>IFC oficial do projeto</strong>, com engenharia modular
        de fachadas planas de alta definição, <strong>iluminação interna em LED difuso</strong> através de
        acetato fosco e acabamento limpo padrão exposição.
      </p>
      {bloco_capa}
    </section>

    <div class="kpis">
      <div class="kpi">
        <div class="kpi-val">{lx:.1f} × {ly:.1f} cm</div>
        <div class="kpi-lbl">Dimensões em planta (Altura: {lz:.1f} cm)</div>
      </div>
      <div class="kpi">
        <div class="kpi-val">1:{projeto.escala_denominador:g}</div>
        <div class="kpi-lbl">Escala arquitetônica fiel ao BIM</div>
      </div>
      <div class="kpi">
        <div class="kpi-val">{qtd_janelas}</div>
        <div class="kpi-lbl">Janelas/portas iluminadas c/ acetato fosco</div>
      </div>
      <div class="kpi">
        <div class="kpi-val">{qtd_pecas} peças</div>
        <div class="kpi-lbl">Engenharia modular c/ encaixes de precisão</div>
      </div>
      <div class="kpi">
        <div class="kpi-val">{qtd_mesas} mesas</div>
        <div class="kpi-lbl">Produção otimizada (~{peso_g:.0f} g PLA)</div>
      </div>
    </div>

    <section class="section">
      <div class="section-tag">Por que esta maquete é diferente</div>
      <h2>Acabamento de Maquetaria Profissional, Sem Gambiarra</h2>
      <div class="features">
        <div class="feat">
          <h3>1. Fidelidade Milimétrica ao IFC</h3>
          <p>As proporções, recuos e aberturas saem diretamente do modelo BIM oficial da obra — removendo paredes internas invisíveis para deixar a peça leve e estruturada.</p>
        </div>
        <div class="feat">
          <h3>2. Fachadas Impressas Deitadas</h3>
          <p>Em vez de imprimir paredes altas em pé (que deixam marcas de camada e suportes feios), cada fachada é impressa plana na mesa: nitidez máxima e esquadrias perfeitas.</p>
        </div>
        <div class="feat">
          <h3>3. Luz LED Difusa + Acetato Fosco</h3>
          <p>Cada janela possui rebaixo interno dedicado para receber acetato fosco — a luz da torre central de LED se espalha de forma suave sem expor o interior nem criar pontos marcados.</p>
        </div>
        <div class="feat">
          <h3>4. Manutenção Fácil e Sem Fio Aparente</h3>
          <p>A base técnica esconde toda a passagem do cabo de energia por baixo, e a cobertura superior encaixa por batente (removível sem cola) para manutenção rápida do LED.</p>
        </div>
      </div>
    </section>

    {secao_3d_html}

    <section class="section">
      <div class="section-tag">Geometria 100% Real do Projeto</div>
      <h2>Visualização 3D — Acabamento Dia vs. Efeito Noturno com LED</h2>
      <p class="section-desc">
        Modelo gerado diretamente a partir das coordenadas reais do arquivo IFC. À esquerda, o aspecto arquitetônico à luz do dia; à direita, o destaque visual das {qtd_janelas} aberturas iluminadas internamente.
      </p>
      <div class="frame dark">
        <img src="{img_3d or ''}" alt="Visualização 3D Dia vs Noite" onclick="abrirZoom(this.src, this.alt)">
      </div>
    </section>

    <section class="section">
      <div class="section-tag">Engenharia Interna — Sistema Híbrido</div>
      <h2>Vista Explodida: Como a Maquete Funciona por Dentro</h2>
      <p class="section-desc">
        Veja as 5 camadas estruturais projetadas sob medida: base firme com túnel para o fio, fachadas com encaixe de precisão, anéis internos vazados com suporte da torre central de LED e tampa removível.
      </p>
      <div class="frame">
        <img src="{img_explodida or ''}" alt="Vista Explodida do Sistema Híbrido" onclick="abrirZoom(this.src, this.alt)">
      </div>
    </section>

    <section class="section">
      <div class="section-tag">Otimização do Modelo BIM</div>
      <h2>Limpeza Inteligente: Casca Externa vs. Interior Descartado</h2>
      <p class="section-desc">
        Nosso sistema identifica automaticamente a envoltória externa real da edificação, eliminando paredes internas, divisórias e cercas irrelevantes para focar 100% na fidelidade das fachadas e na iluminação.
      </p>
      <div class="frame">
        <img src="{img_envoltoria or ''}" alt="Comparativo Antes e Depois da Extração Externa" onclick="abrirZoom(this.src, this.alt)">
      </div>
    </section>

    <section class="section">
      <div class="section-tag">Transparência Total de Produção</div>
      <h2>Catálogo Visual Real de Todas as {qtd_pecas} Peças</h2>
      <p class="section-desc">
        Abaixo estão <strong>todas as {qtd_pecas} peças reais</strong> já prontas para fabricação (clique na imagem para dar zoom e ver cada janela vazada, cada pino de alinhamento, os encaixes rabo-de-andorinha e as esquadrias em destaque escuro).
      </p>
      <div class="frame">
        <img src="{img_catalogo or ''}" alt="Catálogo Real de Todas as Peças da Maquete" onclick="abrirZoom(this.src, this.alt)">
      </div>
    </section>

    <section class="section">
      <div class="section-tag">Planejamento de Impressão 3D</div>
      <h2>Distribuição Otimizada nas {qtd_mesas} Mesas de Produção</h2>
      <p class="section-desc">
        Cada peça já está fatiada dentro da área segura da impressora, separando as mesas com detalhes em 2 cores (esquadrias) das mesas monocromáticas para garantir máxima qualidade e agilidade na entrega.
      </p>
      <div class="frame">
        <img src="{img_mesas or ''}" alt="Layout das Mesas de Impressão 3D" onclick="abrirZoom(this.src, this.alt)">
      </div>
    </section>

    <section class="section">
      <div class="section-tag">Personalização para Aprovação</div>
      <h2>Opções de Acabamento Disponíveis</h2>
      <div class="options">
        <div class="opt featured">
          <h3>Opção Principal — Branco Arquitetônico Iluminado</h3>
          <ul>
            <li>Visual clássico de estúdio de arquitetura em PLA branco fosco</li>
            <li>Esquadrias em grafite escuro destacando cada abertura</li>
            <li>Iluminação interna LED branco quente (3000K) + acetato fosco</li>
            <li>Marquises, platibandas, claraboias e barrilete 100% fiéis ao IFC</li>
          </ul>
        </div>
        <div class="opt">
          <h3>Opção B — Acabamento Colorido / Pintura Real</h3>
          <ul>
            <li>Pintura arquitetônica personalizada conforme o render da obra</li>
            <li>Mesma engenharia modular com encaixes ocultos de precisão</li>
            <li>Iluminação LED interno com difusão suave sem pontos marcados</li>
            <li>Tampa superior removível para manutenção eterna do LED</li>
          </ul>
        </div>
        <div class="opt">
          <h3>Opção C — Escala Sob Medida</h3>
          <ul>
            <li>Este estudo está em <strong>1:{projeto.escala_denominador:g} ({lx:.0f} × {ly:.0f} cm)</strong></li>
            <li>Pode ser ajustado para qualquer tamanho de mesa ou vitrine</li>
            <li>O mesmo sistema modular atende prédios de até 80+ cm de altura</li>
            <li>Aprovação visual completa antes de iniciar a impressão</li>
          </ul>
        </div>
      </div>
    </section>

    <div class="footer">
      Estudo técnico e proposta visual gerados diretamente a partir do arquivo IFC do projeto ({projeto.nome_projeto}).
    </div>
  </div>

  <div id="lightbox" onclick="fecharZoom()">
    <button class="fechar" onclick="fecharZoom()">Fechar ✕</button>
    <img id="lightbox-img" src="" alt="">
    <p id="lightbox-cap"></p>
  </div>

  <script>
    function abrirZoom(src, cap) {{
      document.getElementById('lightbox-img').src = src;
      document.getElementById('lightbox-cap').textContent = cap || '';
      document.getElementById('lightbox').style.display = 'flex';
    }}
    function fecharZoom() {{
      document.getElementById('lightbox').style.display = 'none';
    }}
    document.addEventListener('keydown', function(e) {{ if (e.key === 'Escape') fecharZoom(); }});
  </script>
  {script_3d_js}
</body>
</html>
"""
    caminho_html.write_text(html, encoding="utf-8")
    return caminho_html


# Explicação simples da função acima:
# Monta uma apresentação bonita estilo site/catálogo em um único arquivo HTML
# com todas as imagens embutidas dentro dele — pronta para mostrar ao cliente,
# enviar no WhatsApp ou clicar em "Salvar em PDF" na hora da reunião!
