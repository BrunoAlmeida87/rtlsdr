# Arquitetura

## Visão geral

```text
 Navegador (computador ou celular)                       Computador com o dongle
┌──────────────────────────────────┐   HTTP + WebSocket  ┌─────────────────────────────────────┐
│ Interface Svelte 5 + TypeScript  │ ◄────────────────► │ Backend Python 3.12 (FastAPI/uvicorn)│
│  abas, espectro (Canvas),        │   JSON (estado)     │  ├─ Gerenciador de dispositivos      │
│  cascata (WebGL), áudio          │   binário (FFT,     │  │    rtl-sdr (pyrtlsdr) / simulador │
│  (AudioWorklet)                  │   áudio int16)      │  ├─ DSP (numpy/scipy)                │
└──────────────────────────────────┘                     │  ├─ Abas (serviços + rotas)          │
                                                         │  ├─ Configuração (JSON) e SQLite     │
                                                         │  └─ Decodificadores próprio/externos │
                                                         └─────────────────────────────────────┘
```

- O **backend é o único dono do dongle**. As abas pedem o dongle ao gerenciador, que entrega
  os blocos de IQ para quem estiver inscrito: o DSP interno (Receptor, Aviões) ou um servidor
  rtl_tcp interno que alimenta os decodificadores externos (Navios, Sensores).
- A interface é estática (gerada pelo Vite) e servida pelo próprio backend em
  `http://localhost:8740`. Em desenvolvimento o Vite (porta 5173) repassa `/api` e `/ws`.
- Na fase 5 o mesmo front-end roda sozinho como PWA, trocando o “motor” do backend por um
  motor WebUSB (`frontend/src/lib/motor/tipos.ts` define a interface comum).

### Por que Svelte 5

Interface com muitos controles atualizados em tempo real (nível do sinal 10×/s, RDS, estado
do dongle) e telas pesadas em gráfico. O Svelte compila os componentes para atualizações
diretas no DOM, sem DOM virtual, e o pacote final fica pequeno (~52 KB comprimido na fase 1),
o que ajuda no celular e no modo PWA. O desenho do espectro e da cascata não passa pelo
framework: é Canvas/WebGL desenhado a cada quadro de animação.

## Gerenciador de dispositivos (`backend/sdrstudio/dispositivo/`)

- `driver.py`: interface comum (`Driver`, `DispositivoAberto`, `ParametrosSintonia`).
- `rtl.py`: driver real via pyrtlsdr. Carrega a `rtlsdr.dll` do rtl-sdr-blog **pelo caminho
  completo** (pasta `driver/` junto do programa), evitando pegar uma DLL antiga do PATH.
  Dongles são identificados por número de série (`rtl:<serial>`), não pelo índice USB.
- `simulador.py` + `sim/`: dongle de mentira em tempo real. Gera FM estéreo com RDS, AM, NFM,
  SSB e CW, ruído, desvio DC e saturação de 8 bits, como um RTL-SDR de verdade.
- `gerenciador.py`: posse exclusiva com prioridades. Uma aba interativa pede o dongle; se outra
  aba estiver com ele, a interface pergunta antes de transferir (`DONGLE_OCUPADO`). Capturas
  agendadas (satélites, fase 3) têm prioridade maior (`DONGLE_RESERVADO`). Fecha o dongle após
  alguns segundos ocioso, reconecta sozinho se ele for desconectado e reaplica ganho/PPM/taxa
  quando a configuração muda. Vários dongles = várias abas ao mesmo tempo.
- `stream.py`: distribuição dos blocos de IQ (fila limitada por assinante; quem atrasa perde os
  blocos mais antigos, e a perda é mostrada na interface).

## DSP do receptor (`backend/sdrstudio/dsp/`)

```text
IQ 8 bits (2,4 MS/s) ─► complexo ─┬─► FFT (Blackman-Harris, média, 25 quadros/s) ─► vista do cliente
                                  └─► misturador (NCO) ─► decimação polifásica ─► demodulador
                                         WFM: discriminador → estéreo (piloto 19 kHz) + RDS (57 kHz)
                                         NFM/AM/SSB/CW: reamostragem para 48 kHz → filtro → demod
                                      ─► de-ênfase ─► AGC ─► squelch ─► áudio 48 kHz int16
```

- Todos os filtros guardam estado entre blocos (testado: processar em pedaços dá o mesmo
  resultado que de uma vez).
- RDS: recuperação de portadora por quadratura, filtro casado bifásico, sincronismo por
  síndrome, grupos 0A/0B/2A/2B/4A, tabela de caracteres EBU (acentos), tipos de programa em PT.
- O espectro é recortado no servidor para a **vista** de cada cliente (um ponto por pixel, com
  máximo por intervalo para não sumir com sinais estreitos) e quantizado em 1 byte por ponto.

## Protocolo do receptor (`/ws/receptor`)

Texto (JSON):

- servidor → `{"tipo":"estado", ...}` a cada mudança (frequência, modo, larguras, squelch, …);
- servidor → `{"tipo":"medicao", nivel_db, squelch_aberto, estereo, rds, perdas}` ~10×/s;
- servidor → `{"tipo":"erro", "erro":{codigo, mensagem, dica}}`;
- cliente → comandos `{"cmd":"sintonizar","frequencia_hz":…}`, `modo`, `largura`, `squelch`,
  `audio`, `fft`, `passo`, `centro`, e só deste cliente: `vista` e `receber_audio`.

Binário (little-endian):

| Tipo | Cabeçalho | Dados |
| --- | --- | --- |
| 1 = espectro | `<B tipo><B 0><H pontos><I seq><d inicio_hz><d fim_hz>` (24 bytes) | `pontos` bytes: dB = −150 + v × 160/255 |
| 2 = áudio | `<B tipo><B canais><H 0><I taxa><I quadros>` (12 bytes) | int16 intercalado |

Iniciar/parar o receptor é por REST (`POST /api/receptor/iniciar` com `{forcar}`,
`POST /api/receptor/parar`), para a interface poder tratar a confirmação de transferência.

## Abas de segundo plano (fase 2: Aviões, Navios, Sensores)

Cada uma é um `ServicoAba` (`backend/sdrstudio/abas/comum.py`), que continua rodando quando a
interface muda de aba ou o navegador fecha:

- estados `parado → iniciando → rodando` (ou `erro`), publicados no WebSocket da aba e no
  evento global `abas` (o cabeçalho da interface mostra quem está ligado; `GET /api/abas`);
- um tique por segundo, que envia o quadro atual aos clientes e grava o histórico no SQLite;
- se o dongle for transferido para outra aba ou desconectado, a aba para e diz o motivo.

```text
 Aviões    dongle 1090 MHz, 2 MS/s ─► DemoduladorModoS (preâmbulo, bits, nível)
                                       ─► modos.decodificar (CRC-24, correção de 1 bit, DF0/4/5/11/16/17/18/20/21)
           rede Beast/AVR/SBS ───────► (mesmo caminho; SBS entra já decodificado)
                                       ─► Rastreador (CPR global/local, plausibilidade, alcance por setor)
                                       ─► WebSocket /ws/avioes + SQLite + saídas Beast/AVR/SBS

 Navios    dongle 162 MHz ─► ServidorRtlTcp (127.0.0.1, porta aleatória) ─► AIS-catcher -o 5
 Sensores  dongle 433,92 MHz ─► ServidorRtlTcp ─► rtl_433 -F json
                                       ─► ProcessoGerenciado (stdout JSON, linha a linha)
                                       ─► tratar_json ─► WebSocket + SQLite (+ MQTT pelo rtl_433)
```

- `decodificadores/rtl_tcp.py`: cabeçalho `RTL0` com o tuner R828D; aceita só os comandos 1
  (frequência) e 2 (taxa) dentro dos limites do V4; os demais (ganho, PPM, AGC, bias-tee) são
  ignorados de propósito.
- `decodificadores/processo.py`: reinício com espera crescente, desiste após 5 quedas em 2 min,
  registro circular das mensagens (aba **Registro**), *Job Object* no Windows, e mensagem clara
  quando o Windows nem abre o programa (DLL faltando, código 0xC0000135).
- `decodificadores/catalogo.py` fixa versão, endereço, tamanho e SHA-256 de cada pacote;
  `localizador.py` encontra o executável e lê a versão; `instalador.py` baixa, confere e
  extrai; `gestor.py` junta tudo para a API (`/api/decodificadores`).

Protocolos (JSON) de cada aba, em `/ws/avioes`, `/ws/navios` e `/ws/sensores`:

| Mensagem | Quando | Conteúdo |
| --- | --- | --- |
| `estado` | ao conectar e a cada mudança | situação, dongle, mensagem, extras da aba (fonte, estação, processo externo) |
| `rastros` | ao conectar (Aviões, Navios) | rastro de cada alvo; depois o navegador acumula as posições dos quadros |
| `avioes` / `navios` | 1×/s | lista atual + estatísticas (+ alcance da sessão nos Aviões) |
| `sensores` | quando algo muda | últimas leituras desta sessão |
| `novo_sensor` | primeiro pacote de um sensor | o sensor, para a interface avisar |

Ligar e desligar é por REST (`POST /api/<aba>/iniciar` com `{forcar, dispositivo}` e
`/parar`), como no Receptor. Histórico: `GET /api/avioes/historico`, `/api/avioes/historico/<icao>`,
`/api/avioes/estatisticas`, `/api/navios/historico[/<mmsi>]`, `/api/sensores`,
`/api/sensores/<id>/leituras?horas=`.

### Interface

- Mapa: Leaflet 1.9.4 (`frontend/src/lib/mapa/Mapa.svelte`), blocos do OpenStreetMap ou do
  servidor configurado; no tema escuro os blocos são escurecidos por filtro CSS. Marcadores são
  reaproveitados a cada quadro (`camada-avioes.ts`, `camada-navios.ts`); rastros em canvas.
- Cores: altitude numa escala sequencial de luminosidade monotônica (amarelo baixo → roxo alto);
  tipos de navio e séries dos gráficos com a paleta categórica de `app.css` (`--serie-1…8`),
  sempre com legenda e texto junto, nunca só a cor.
- Gráficos em SVG próprio (`src/lib/graficos/`): linha do tempo dos sensores com cursor e balão,
  colunas por hora/dia e o diagrama polar de alcance.

## Áudio no navegador

`AudioWorklet` com uma fila (jitter buffer) de ~150 ms que corrige a deriva entre o relógio do
dongle e o da placa de som (ajuste de velocidade de no máximo ±0,5 %) e reamostra para a taxa
da placa. Em páginas sem contexto seguro (celular em `http://192.168…`) o AudioWorklet não
existe; aí o player usa `ScriptProcessorNode` com a mesma fila.

## Segurança

- O servidor escuta só em `127.0.0.1`. Ao ativar o acesso pela rede, reinicia em `0.0.0.0`.
- Proteção contra *DNS rebinding*: o cabeçalho `Host` tem que ser um nome local ou um IP do
  próprio computador; WebSocket só com `Origin` igual ao `Host`.
- Acesso pela rede exige senha (scrypt); sessão por cookie `HttpOnly`, `SameSite=Strict`,
  assinada com HMAC e invalidada ao trocar a senha; limite de tentativas.
- Trocar a senha ou ligar/desligar o acesso pela rede só é aceito vindo do próprio computador.
- O mesmo vale para instalar um decodificador ou trocar o executável/opções dele (é o que o
  SDR Studio executa); a chave `decodificadores` não pode ser mudada pelo `PATCH /api/config`.
- Downloads só das URLs fixas no catálogo, conferidos por SHA-256 antes de extrair.
- A atribuição do mapa (HTML vindo da configuração) passa por um filtro que só deixa texto e
  links http(s).

## Dados e configuração

- `config.json` (gravação atômica com cópia `.bak`; arquivo corrompido é guardado à parte e o
  programa volta para a última cópia boa ou para o padrão, avisando na interface).
- `dados.sqlite` com migrações versionadas: memórias do receptor; aviões vistos por dia,
  posições (no máximo 1 a cada 10 s por avião) e alcance por setor; navios e posições;
  sensores e leituras. O histórico antigo é apagado conforme os dias escolhidos em cada aba.
- Logs rotativos (5 × 5 MB) e os últimos registros também em memória para a tela “Sobre”.

## Testes

| Onde | O quê |
| --- | --- |
| `backend/tests` (pytest) | filtros em blocos, FFT, cada demodulador com sinal sintético, estéreo, RDS (inclusive perda de sincronismo), AGC/squelch, gerenciador (prioridades, transferência, desconexão e reconexão com dongle falso), configuração (corrompida, migração), segurança, API HTTP/WebSocket, script do driver; fase 2: Mode S/ADS-B (vetores publicados, CRC e correção, CPR, Gillham), rastreador, entrada/saída Beast/AVR/SBS, quadros AIS e 433 MHz do simulador, rtl_tcp interno, processo externo (reinício, desistência, DLL faltando), instalador (SHA-256, zip slip, x64), API das abas |
| `backend/tests/falsos` | decodificador falso que imita o AIS-catcher e o rtl_433 (conecta no rtl_tcp e escreve JSON) |
| `frontend/src/**/*.test.ts` (Vitest) | protocolo binário, leitura de frequências digitadas, matemática do zoom, fila de áudio; unidades e formatação em PT, geometria e cores do mapa, escalas dos gráficos |
| `frontend/tests/e2e` (Playwright) | sobe o backend com o simulador e usa a interface de verdade no Chromium: Receptor, Configurações, Aviões, Navios e Sensores (com o decodificador falso) |
| CI (`.github/workflows/ci.yml`) | tudo acima em Linux e Windows + download do driver rtl-sdr-blog e carga da DLL no Windows x64 + AIS-catcher e rtl_433 oficiais decodificando o simulador no Windows x64 |
