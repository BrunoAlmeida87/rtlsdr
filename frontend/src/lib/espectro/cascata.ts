/**
 * Cascata (waterfall): uma linha por quadro de espectro, a mais nova em cima.
 *
 * Desenho em WebGL (textura circular de 1 byte por ponto + paleta aplicada no shader). Se o
 * navegador não tiver WebGL, usa Canvas 2D. Guarda o histórico com a faixa de frequências de
 * cada linha, então ao mudar o zoom as linhas antigas são redesenhadas na nova escala.
 */
import { tabelaPaleta } from './paletas';
import { type Vista, reamostrarLinha } from './vista';

interface Linha {
  valores: Uint8Array;
  inicio: number;
  fim: number;
}

const VERTICE = `
attribute vec2 a_pos;
varying vec2 v_uv;
void main() {
  v_uv = vec2(a_pos.x * 0.5 + 0.5, 0.5 - a_pos.y * 0.5);
  gl_Position = vec4(a_pos, 0.0, 1.0);
}`;

const FRAGMENTO = `
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
uniform sampler2D u_dados;
uniform sampler2D u_paleta;
uniform float u_linha;
uniform float u_altura;
uniform float u_piso;
uniform float u_passo;
uniform float u_min;
uniform float u_max;
varying vec2 v_uv;
void main() {
  float t = fract((u_linha + 0.5 - v_uv.y * u_altura) / u_altura);
  float v = texture2D(u_dados, vec2(v_uv.x, t)).r * 255.0;
  float db = u_piso + v * u_passo;
  float n = clamp((db - u_min) / (u_max - u_min), 0.0, 1.0);
  gl_FragColor = texture2D(u_paleta, vec2(n * (255.0 / 256.0) + 0.5 / 256.0, 0.5));
}`;

export class Cascata {
  readonly modo: 'webgl' | 'canvas';
  private gl: WebGLRenderingContext | null = null;
  private ctx2d: CanvasRenderingContext2D | null = null;
  private texDados: WebGLTexture | null = null;
  private texPaleta: WebGLTexture | null = null;
  private uniforms: Record<string, WebGLUniformLocation | null> = {};
  private largura = 0; // pontos por linha
  private altura = 0; // linhas guardadas
  private linhaAtual = 0;
  private historico: Linha[] = [];
  private vista: Vista = { inicio: 0, fim: 1 };
  private piso = -150;
  private passo = 160 / 255;
  private dbMin = -105;
  private dbMax = -25;
  private paleta = 'classica';
  private sujo = true;
  private bufferLinha = new Uint8Array(0);

  constructor(private readonly canvas: HTMLCanvasElement) {
    const gl = (canvas.getContext('webgl', {
      alpha: false,
      antialias: false,
      preserveDrawingBuffer: false,
    }) ?? null) as WebGLRenderingContext | null;
    if (gl && this.iniciarWebgl(gl)) {
      this.gl = gl;
      this.modo = 'webgl';
    } else {
      this.ctx2d = canvas.getContext('2d', { alpha: false });
      this.modo = 'canvas';
    }
  }

  private iniciarWebgl(gl: WebGLRenderingContext): boolean {
    const compilar = (tipo: number, fonte: string) => {
      const s = gl.createShader(tipo)!;
      gl.shaderSource(s, fonte);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
        console.warn('Shader da cascata falhou:', gl.getShaderInfoLog(s));
        return null;
      }
      return s;
    };
    const vs = compilar(gl.VERTEX_SHADER, VERTICE);
    const fs = compilar(gl.FRAGMENT_SHADER, FRAGMENTO);
    if (!vs || !fs) return false;
    const prog = gl.createProgram()!;
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return false;
    gl.useProgram(prog);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const pos = gl.getAttribLocation(prog, 'a_pos');
    gl.enableVertexAttribArray(pos);
    gl.vertexAttribPointer(pos, 2, gl.FLOAT, false, 0, 0);
    for (const nome of ['u_dados', 'u_paleta', 'u_linha', 'u_altura', 'u_piso', 'u_passo', 'u_min', 'u_max']) {
      this.uniforms[nome] = gl.getUniformLocation(prog, nome);
    }
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    const criarTextura = (unidade: number) => {
      const t = gl.createTexture()!;
      gl.activeTexture(gl.TEXTURE0 + unidade);
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      return t;
    };
    this.texDados = criarTextura(0);
    this.texPaleta = criarTextura(1);
    gl.uniform1i(this.uniforms.u_dados, 0);
    gl.uniform1i(this.uniforms.u_paleta, 1);
    this.enviarPaleta(gl);
    return true;
  }

  private enviarPaleta(gl: WebGLRenderingContext): void {
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, this.texPaleta);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 256, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, tabelaPaleta(this.paleta));
  }

  /**
   * Ajusta o tamanho do desenho. `largura` = pontos por linha (pixels do canvas na horizontal),
   * `alturaPx` = altura do canvas em pixels, `linhas` = quantas linhas de histórico guardar.
   */
  redimensionar(largura: number, alturaPx: number, linhas = alturaPx): void {
    largura = Math.max(16, Math.min(4096, Math.round(largura)));
    linhas = Math.max(16, Math.min(2048, Math.round(linhas)));
    const alturaCanvas = this.modo === 'webgl' ? Math.max(16, Math.round(alturaPx)) : linhas;
    if (this.canvas.width !== largura || this.canvas.height !== alturaCanvas) {
      this.canvas.width = largura;
      this.canvas.height = alturaCanvas;
      this.sujo = true;
    }
    if (largura === this.largura && linhas === this.altura) return;
    this.largura = largura;
    this.altura = linhas;
    this.bufferLinha = new Uint8Array(largura);
    if (this.historico.length > linhas) this.historico.splice(0, this.historico.length - linhas);
    this.reconstruir();
  }

  definirVista(vista: Vista): void {
    if (vista.inicio === this.vista.inicio && vista.fim === this.vista.fim) return;
    this.vista = { ...vista };
    this.reconstruir();
  }

  definirEscala(piso: number, passo: number, dbMin: number, dbMax: number): void {
    this.piso = piso;
    this.passo = passo;
    this.dbMin = dbMin;
    this.dbMax = Math.max(dbMin + 1, dbMax);
    if (this.modo === 'canvas') this.reconstruir();
    this.sujo = true;
  }

  definirPaleta(id: string): void {
    if (id === this.paleta) return;
    this.paleta = id;
    if (this.gl) this.enviarPaleta(this.gl);
    else this.reconstruir();
    this.sujo = true;
  }

  limpar(): void {
    this.historico = [];
    this.reconstruir();
  }

  adicionarLinha(valores: Uint8Array, inicio: number, fim: number): void {
    if (this.largura === 0) return;
    this.historico.push({ valores: valores.slice(), inicio, fim });
    if (this.historico.length > this.altura) this.historico.shift();
    reamostrarLinha(valores, { inicio, fim }, this.vista, this.bufferLinha);
    this.linhaAtual = (this.linhaAtual + 1) % this.altura;
    if (this.gl) {
      const gl = this.gl;
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.texDados);
      gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, this.linhaAtual, this.largura, 1, gl.LUMINANCE, gl.UNSIGNED_BYTE, this.bufferLinha);
    } else if (this.ctx2d) {
      const c = this.ctx2d;
      c.drawImage(this.canvas, 0, 0, this.largura, this.altura - 1, 0, 1, this.largura, this.altura - 1);
      c.putImageData(this.linhaParaImagem(this.bufferLinha), 0, 0);
    }
    this.sujo = true;
  }

  /** Refaz a textura inteira a partir do histórico (após zoom ou redimensionamento). */
  private reconstruir(): void {
    if (this.largura === 0 || this.altura === 0) return;
    const n = this.historico.length;
    if (this.gl) {
      const gl = this.gl;
      const dados = new Uint8Array(this.largura * this.altura);
      // A linha mais nova fica no índice n-1; as anteriores logo abaixo (índices menores).
      for (let i = 0; i < n; i++) {
        const l = this.historico[i];
        reamostrarLinha(l.valores, l, this.vista, dados.subarray(i * this.largura, (i + 1) * this.largura));
      }
      this.linhaAtual = Math.max(0, n - 1);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.texDados);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.LUMINANCE, this.largura, this.altura, 0, gl.LUMINANCE, gl.UNSIGNED_BYTE, dados);
    } else if (this.ctx2d) {
      const c = this.ctx2d;
      c.fillStyle = '#000';
      c.fillRect(0, 0, this.largura, this.altura);
      const linha = new Uint8Array(this.largura);
      for (let i = 0; i < n; i++) {
        const l = this.historico[n - 1 - i];
        reamostrarLinha(l.valores, l, this.vista, linha);
        c.putImageData(this.linhaParaImagem(linha), 0, i);
      }
    }
    this.sujo = true;
  }

  private linhaParaImagem(linha: Uint8Array): ImageData {
    const img = new ImageData(this.largura, 1);
    const tabela = tabelaPaleta(this.paleta);
    const escala = 255 / (this.dbMax - this.dbMin);
    for (let x = 0; x < this.largura; x++) {
      const db = this.piso + linha[x] * this.passo;
      const k = Math.max(0, Math.min(255, Math.round((db - this.dbMin) * escala))) * 4;
      img.data[x * 4] = tabela[k];
      img.data[x * 4 + 1] = tabela[k + 1];
      img.data[x * 4 + 2] = tabela[k + 2];
      img.data[x * 4 + 3] = 255;
    }
    return img;
  }

  /** Desenha se houve mudança. Chamar a cada quadro de animação. */
  desenhar(): void {
    if (!this.sujo || !this.gl) {
      this.sujo = false;
      return;
    }
    const gl = this.gl;
    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    gl.uniform1f(this.uniforms.u_linha, this.linhaAtual);
    gl.uniform1f(this.uniforms.u_altura, this.altura);
    gl.uniform1f(this.uniforms.u_piso, this.piso);
    gl.uniform1f(this.uniforms.u_passo, this.passo);
    gl.uniform1f(this.uniforms.u_min, this.dbMin);
    gl.uniform1f(this.uniforms.u_max, this.dbMax);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, this.texDados);
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, this.texPaleta);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    this.sujo = false;
  }
}
