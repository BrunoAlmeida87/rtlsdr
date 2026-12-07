# SDR Studio

Central de rádio para o **RTL-SDR Blog V4** (tuner R828D, ~500 kHz a 1,766 GHz, só recepção).
Um programa só, em português, com uma aba por função: receptor de rádio, scanner, analisador
de espectro, aviões (ADS-B), navios (AIS), satélites meteorológicos, sensores 433 MHz,
radiossondas, APRS, HF digital (FT8/WSPR) e gravação.

O SDR Studio roda no computador (Windows 10/11 64 bits) como um servidor local e a interface
abre no navegador em `http://localhost:8740`. Dá para usar também pelo celular, na mesma rede
Wi-Fi, com senha.

![Aba Receptor com o simulador: espectro, cascata e RDS](docs/imagens/receptor.png)

> **Somente recepção de sinais abertos** (aviação, marítimo, meteorologia, radioamador,
> broadcast, sensores). Não implementar decodificação de comunicações privadas (telefonia,
> pagers, rádio de segurança pública, sinais criptografados), em respeito à legislação
> brasileira (Lei 9.472/97 e Lei 9.296/96). Veja [docs/legal.md](docs/legal.md).

## Situação do desenvolvimento

| Fase | Conteúdo | Situação |
| --- | --- | --- |
| 1 | Estrutura, gerenciador de dongles, simulador, abas **Receptor** e **Configurações** | ✅ pronta para teste |
| 2 | Aviões (ADS-B), Navios (AIS), Sensores 433/315 MHz | a fazer |
| 3 | Satélites (Meteor-M), Radiossondas, APRS, HF digital | a fazer |
| 4 | Scanner, Analisador, Gravação | a fazer |
| 5 | Modo navegador (PWA + WebUSB, sem instalar) | a fazer |
| 6 | Instalador para Windows, ícone na bandeja, iniciar com o Windows | a fazer |

Até a fase 6 o programa roda a partir do código-fonte, como descrito abaixo.

## O que já funciona (fase 1)

**Receptor**
- Espectro e cascata (waterfall) com zoom, deslocamento, escala de dB automática ou manual,
  5 paletas e retenção de picos.
- Clique no espectro para sintonizar; arraste a faixa amarela; roda do mouse muda um passo;
  **Ctrl + roda** (ou pinça no celular) dá zoom; duplo clique mostra a faixa toda.
- Mostrador de frequência no estilo de rádio: gire cada dígito com a roda, clique em cima/embaixo,
  ou dê **duplo clique e digite** (`97,5`, `1000k`, `7.150 kHz`, `1,2G`).
- Modos **WFM** (estéreo, de-ênfase 75 µs, **RDS** com nome da estação, texto, tipo de programa e
  relógio), **NFM**, **AM**, **USB**, **LSB** e **CW**; largura de filtro ajustável; squelch;
  AGC de áudio.
- Faixas prontas (FM, OM, ondas curtas, aviação, marítimo, radioamador, ISM 433, sondas,
  satélites) e **memórias** com grupos e favoritos.
- O rádio continua tocando quando você troca de aba.

**Configurações**
- Lista de dongles (vários ao mesmo tempo, identificados pelo número de série), apelido,
  ganho manual/automático, correção PPM, taxa de amostragem, AGC do RTL2832U, **bias-tee**
  (com aviso antes de ligar), teste de comunicação e dongle padrão.
- Localização da estação, tema claro/escuro, porta do servidor.
- Acesso pela rede local com senha (celular/tablet), registro (log) do programa.

**Por baixo**
- Só um programa por vez usa cada dongle; se outra aba pedir o mesmo dongle, o SDR Studio
  pergunta antes de transferir. Se o dongle for desconectado, ele tenta reconectar sozinho.
- **Simulador**: um dongle de mentira que gera estações FM (com estéreo e RDS), AM, NFM, SSB
  e CW. Serve para testar tudo sem hardware.

## Instalar e rodar (a partir do código-fonte)

### Windows 10/11 (64 bits)

1. Instale o **Python 3.12** de 64 bits (o último instalador para Windows da série 3.12 é o
   3.12.10, em <https://www.python.org/downloads/windows/>). Marque “Add python.exe to PATH”.
2. Instale o **Node.js 22 LTS** (<https://nodejs.org/>) — só é necessário para gerar a interface.
3. Baixe este repositório (botão “Code → Download ZIP” ou `git clone`).
4. Abra o **PowerShell** na pasta do projeto e rode:

   ```powershell
   .\tools\dev.ps1
   ```

   Na primeira vez ele cria o ambiente Python, instala as dependências, gera a interface e
   abre o navegador com o **simulador** (não precisa de dongle).

   Se o PowerShell recusar o script, rode uma vez
   `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` e tente de novo.

5. Com o **RTL-SDR Blog V4** conectado:
   1. Instale o driver USB **WinUSB** com o **Zadig** — passo a passo em
      [docs/driver-windows.md](docs/driver-windows.md). Isso é feito uma vez só.
   2. Rode:

      ```powershell
      .\tools\dev.ps1 -Dongle
      ```

      Na primeira vez ele baixa a biblioteca do driver **rtl-sdr-blog V1.4.1** (a versão
      oficial com suporte ao V4), confere o SHA-256 e grava em `backend\driver\`.

### Linux e macOS (desenvolvimento)

```bash
tools/dev.sh             # simulador
tools/dev.sh --dongle    # dongle real
```

Para usar o dongle no Linux é preciso a `librtlsdr` do fork rtl-sdr-blog compilada a partir do
código-fonte (<https://github.com/rtlsdrblog/rtl-sdr-blog>) e o módulo `dvb_usb_rtl28xxu`
bloqueado no kernel (veja o README do rtl-sdr-blog).

### Opções da linha de comando

```text
python -m sdrstudio [--simulador] [--porta 8740] [--dados PASTA] [--sem-navegador] [--depurar]
```

| Opção | Para quê |
| --- | --- |
| `--simulador` | usa só o dongle simulado |
| `--porta N` | outra porta (padrão 8740) |
| `--dados PASTA` | guarda configuração, banco e logs em uma pasta só (modo portátil) |
| `--sem-navegador` | não abre o navegador sozinho |
| `--depurar` | registro detalhado |

Onde ficam os dados no Windows: configuração em `%APPDATA%\SDR Studio`, banco de dados,
cache e logs em `%LOCALAPPDATA%\SDR Studio`, gravações em `Documentos\SDR Studio`.

## Como testar a fase 1

### Sem dongle (simulador)

1. Rode `.\tools\dev.ps1` (Windows) ou `tools/dev.sh` (Linux) e abra `http://localhost:8740`.
2. Na aba **Receptor**, clique em **Ligar**. Deve aparecer o espectro com estações e, em
   alguns segundos, **SIMULA97** no painel de RDS, com “Estéreo” e “RDS” em verde. O som é uma
   melodia diferente em cada canal.
3. Clique no pico em **98,3 MHz**: o RDS muda para **TESTE FM**.
4. Experimente o zoom (Ctrl + roda), arrastar o espectro, o mostrador de frequência e o
   medidor de sinal (clique nele para posicionar o squelch).
5. Em **Faixas → Aviação**, troque para 118,1 MHz (AM, transmissão intermitente) ou
   127,85 MHz; em **Radioamador 40 m** há uma estação LSB em 7,150 MHz; CW em 7,025 MHz.
6. Salve uma **memória**, mude de frequência e clique nela para voltar.
7. Em **Configurações**, veja o dongle “Simulador”, teste o tema claro e o botão “Testar
   comunicação”. Feche e abra o programa: frequência, modo e ajustes são lembrados.

### Com o RTL-SDR Blog V4

1. Instale o WinUSB com o Zadig e rode `.\tools\dev.ps1 -Dongle`.
2. Em **Configurações**, o dongle aparece com o número de série; “Testar comunicação” deve
   mostrar **tuner R828D**. Se não aparecer, veja “Problemas comuns” abaixo.
3. No **Receptor**, ligue e sintonize uma FM local (88–108 MHz). O RDS das emissoras que
   transmitem deve aparecer. Ajuste o ganho do tuner na seção **Dongle** (comece perto de
   30 dB; com antena externa, reduza se aparecerem estações “fantasma”).
4. Aviação (118–137 MHz, AM) e marítimo (156–162 MHz, NFM) dependem da antena e da região.
5. Ondas curtas e médias (abaixo de 28,8 MHz) usam o conversor interno do V4: sintonize
   normalmente (ex.: 9,650 MHz em AM).
6. **Bias-tee**: só ligue com LNA ou antena ativa conectada (o programa pede confirmação).

### Pelo celular (opcional)

Em **Configurações → Acesso pelo celular**, defina uma senha e ative o acesso pela rede. Abra
no celular o endereço mostrado (ex.: `http://192.168.0.10:8740`). O Windows pode perguntar no
Firewall: permita em “Redes privadas”.

### Testes automatizados

```bash
tools/dev.sh --testes        # Linux/macOS
```

```powershell
.\tools\dev.ps1 -Testes      # Windows
```

Rodam: testes do backend (pytest: DSP, demodulação com sinais sintéticos, RDS, gerenciador de
dongles, configuração, segurança, API e o script do driver), verificação de estilo (ruff) e
tipos (mypy), testes da interface (Vitest) e testes de ponta a ponta no Chromium com o
simulador (Playwright). A integração contínua (GitHub Actions) roda tudo isso no Linux e no
Windows e ainda baixa o driver rtl-sdr-blog e confere que a DLL carrega no Windows x64.

## Problemas comuns

| Mensagem | O que fazer |
| --- | --- |
| **Biblioteca do driver RTL-SDR … não encontrada** | Rode `python tools/baixar_driver.py` (ou `.\tools\dev.ps1 -Dongle`). |
| **Dongle não encontrado** / “Nenhum RTL-SDR encontrado” | Confira o cabo e a porta USB (evite hubs) e clique em “Procurar novamente” em Configurações. |
| **O Windows está usando o driver errado para o dongle** | Instale o WinUSB com o Zadig ([docs/driver-windows.md](docs/driver-windows.md)). |
| **O dongle está sendo usado por outro programa** | Feche SDR#, SDR++, dump1090, rtl_tcp etc. |
| **Não foi possível abrir a porta 8740** | Já existe um SDR Studio aberto? Ou rode com `--porta 8750`. |
| Sem som no navegador | Clique em “Ativar áudio” (o navegador exige um clique) e confira o volume. |

Diagnóstico do driver: `python tools/verificar_driver.py` mostra se a DLL carrega e lista os
dongles. O registro do programa fica em **Configurações → Sobre → Ver registro**.

## Estrutura

```text
backend/            servidor Python (FastAPI) — DSP, dongles, decodificadores, API
  sdrstudio/
    dispositivo/    driver rtl-sdr, simulador, gerenciador (posse exclusiva dos dongles)
    dsp/            filtros, FFT, demoduladores (WFM+RDS, NFM, AM, SSB, CW), AGC, squelch
    sim/            gerador de sinais do simulador
    abas/           uma pasta por aba (receptor, configuracoes, …)
    api/            sistema, sessão e eventos
  tests/            testes automatizados (pytest)
frontend/           interface (Svelte 5 + TypeScript + Vite)
  src/abas/         telas de cada aba
  src/lib/          áudio, espectro/cascata, protocolo, estado
  tests/e2e/        testes de ponta a ponta (Playwright)
tools/              scripts: desenvolvimento, download e diagnóstico do driver
docs/               documentação
```

Mais detalhes em [docs/arquitetura.md](docs/arquitetura.md) e, sobre os programas externos das
próximas fases, em [docs/decodificadores.md](docs/decodificadores.md).

## Licença

GPL-3.0-or-later (veja [LICENSE](LICENSE)). O driver rtl-sdr-blog e os decodificadores externos
têm licenças próprias e são baixados das fontes oficiais.
