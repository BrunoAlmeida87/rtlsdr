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
                                                         │  └─ Decodificadores externos (fase 2+)│
                                                         └─────────────────────────────────────┘
```

- O **backend é o único dono do dongle**. As abas pedem o dongle ao gerenciador, que entrega
  os blocos de IQ para quem estiver inscrito (DSP interno, e nas próximas fases os
  decodificadores externos por pipe/rtl_tcp/arquivo).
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

## Dados e configuração

- `config.json` (gravação atômica com cópia `.bak`; arquivo corrompido é guardado à parte e o
  programa volta para a última cópia boa ou para o padrão, avisando na interface).
- `dados.sqlite` (memórias do receptor; nas próximas fases, histórico de aviões, navios etc.),
  com migrações versionadas.
- Logs rotativos (5 × 5 MB) e os últimos registros também em memória para a tela “Sobre”.

## Testes

| Onde | O quê |
| --- | --- |
| `backend/tests` (pytest) | filtros em blocos, FFT, cada demodulador com sinal sintético, estéreo, RDS (inclusive perda de sincronismo), AGC/squelch, gerenciador (prioridades, transferência, desconexão e reconexão com dongle falso), configuração (corrompida, migração), segurança, API HTTP/WebSocket, script do driver |
| `frontend/src/**/*.test.ts` (Vitest) | protocolo binário, leitura de frequências digitadas, matemática do zoom, fila de áudio |
| `frontend/tests/e2e` (Playwright) | sobe o backend com o simulador e usa a interface de verdade no Chromium |
| CI (`.github/workflows/ci.yml`) | tudo acima em Linux e Windows + download do driver rtl-sdr-blog e carga da DLL no Windows x64 |
