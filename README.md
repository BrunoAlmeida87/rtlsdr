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
| 1 | Estrutura, gerenciador de dongles, simulador, abas **Receptor** e **Configurações** | ✅ aprovada |
| 2 | **Aviões** (ADS-B), **Navios** (AIS), **Sensores** 433/315 MHz, assistente de decodificadores | ✅ pronta para teste |
| 3 | Satélites (Meteor-M), Radiossondas, APRS, HF digital | a fazer |
| 4 | Scanner, Analisador, Gravação | a fazer |
| 5 | Modo navegador (PWA + WebUSB, sem instalar) | a fazer |
| 6 | Instalador para Windows, ícone na bandeja, iniciar com o Windows | a fazer |

Até a fase 6 o programa roda a partir do código-fonte, como descrito abaixo.

## O que já funciona (fases 1 e 2)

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

**Aviões (ADS-B, 1090 MHz)**
- Decodificador próprio de Mode S/ADS-B (não precisa instalar nada): posição, altitude,
  velocidade, rumo, razão de subida, squawk, indicativo, categoria e país de registro.
- Mapa com ícones girados pelo rumo e coloridos pela altitude, rastros, rótulos, anéis de
  distância e o contorno do **alcance da antena**; alertas de emergência (7500/7600/7700).
- Tabela ordenável com busca, painel de detalhes, **histórico** (quem passou, com a trajetória
  gravada) e **estatísticas** (diagrama polar de alcance, aviões por hora e por dia).
- Também recebe de outro receptor pela rede (dump1090/readsb: Beast, AVR ou SBS) e repassa as
  mensagens nos mesmos formatos (portas 30005/30002/30003) para outros programas.

**Navios (AIS, 161,975 e 162,025 MHz)** — com o AIS-catcher
- Mapa com ícone por tipo de embarcação, estações costeiras e auxílios à navegação, rastros.
- Tabela, detalhes (nome, indicativo, IMO, tipo, situação, destino, dimensões, calado),
  histórico com o trajeto gravado e o registro do AIS-catcher para diagnóstico.

**Sensores (433/315 MHz)** — com o rtl_433
- Cartões com as leituras (temperatura, umidade, pressão, vento, chuva, bateria…), seção
  própria para sensores de pneu (**TPMS**), gráficos de 1 h a 30 dias, apelido, ocultar e
  remover sensores, várias frequências alternadas e envio por **MQTT** (Home Assistant etc.).

**Configurações**
- **Decodificadores externos**: mostra o que está instalado e a versão; no Windows baixa o
  pacote oficial (com confirmação, mostrando endereço, tamanho, SHA-256 e licença) e confere o
  arquivo; aceita o caminho de um executável que você já tenha.
- **Mapa**: servidor de blocos (OpenStreetMap por padrão, ou um seu, inclusive local).
- Lista de dongles (vários ao mesmo tempo, identificados pelo número de série), apelido,
  ganho manual/automático, correção PPM, taxa de amostragem, AGC do RTL2832U, **bias-tee**
  (com aviso antes de ligar), teste de comunicação e dongle padrão.
- Localização da estação, tema claro/escuro, porta do servidor.
- Acesso pela rede local com senha (celular/tablet), registro (log) do programa.

**Por baixo**
- Só um programa por vez usa cada dongle; se outra aba pedir o mesmo dongle, o SDR Studio
  pergunta antes de transferir. Se o dongle for desconectado, ele tenta reconectar sozinho.
- **Simulador**: um dongle de mentira que gera estações FM (com estéreo e RDS), AM, NFM, SSB
  e CW, aviões ADS-B em 1090 MHz, navios AIS em 162 MHz e sensores em 433,92 MHz (termômetros
  e TPMS). Serve para testar tudo sem hardware.
- Aviões, Navios e Sensores continuam recebendo em segundo plano quando você troca de aba (o
  cabeçalho mostra quais estão ligadas). Com um dongle só, uma aba por vez; com dois ou mais,
  cada aba pode usar o seu.

![Aba Aviões com o simulador: mapa (sem os blocos do OpenStreetMap, que vêm da internet), alcance, detalhes e tabela](docs/imagens/avioes.png)

![Aba Sensores com o simulador e o rtl_433: termômetros, TPMS e gráficos](docs/imagens/sensores.png)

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

## Como testar a fase 2

### Sem dongle (simulador)

1. Rode `.\tools\dev.ps1` (Windows) ou `tools/dev.sh` (Linux) e abra `http://localhost:8740`.
2. Em **Configurações → Localização da estação**, informe sua posição (ou use São Paulo:
   `-23,5505` / `-46,6333`) e salve. Ela é usada para distâncias e o alcance.
3. **Aviões** → **Receber aviões**. Em poucos segundos aparecem ~14 aviões simulados
   (indicativos SIM…, TST…, SDR…) se movendo no mapa, um deles em **emergência 7700** (faixa
   vermelha no topo). Clique num avião (no mapa ou na tabela) para ver os detalhes; veja
   **Estatísticas** (o diagrama de alcance se forma) e **Histórico** (clique num avião para ver
   a trajetória gravada).
4. **Configurações → Decodificadores externos**: no Windows, clique em **Baixar e instalar**
   no AIS-catcher e no rtl_433. A caixa de confirmação mostra de onde vem o arquivo, o tamanho,
   o SHA-256 e a licença; a barra mostra o download e o estado muda para **Pronto**.
   (No Linux, instale pelos pacotes da distribuição ou informe o caminho em “Usar outro
   executável…”.)
5. **Navios** → **Receber navios** (confirme a transferência do dongle, já que o simulador é
   um dongle só). Aparecem 8 estações simuladas em volta da sua localização (ou de Santos, se
   ela não estiver definida): cargueiro, navio-tanque, passageiros, pesca, rebocador, veleiro,
   lancha e uma estação costeira. Veja os detalhes e o **Registro**.
6. **Sensores** → **Receber sensores**. Em até ~30 s aparecem dois termômetros **Nexus-TH**
   e quatro sensores de pneu **Citroen** (TPMS). Clique num deles: gráficos, apelido, ocultar.
   Com o tempo podem surgir outros, como “Truck”, “Renault” ou “FHT”, com valores sem sentido:
   é o rtl_433 reconhecendo o mesmo sinal como outro modelo, o que também acontece com sinais
   reais. Use **Ocultar** neles.
7. Com uma aba ligada, vá para outra: o cabeçalho mostra a etiqueta da aba que continua
   recebendo. Ajustes (unidades, rastros, fonte pela rede, frequências, MQTT) ficam em
   **Ajustes** dentro de cada aba.

### Com o RTL-SDR Blog V4

1. **Aviões**: antena para 1090 MHz (a antena telescópica do kit com cada elemento com cerca de
   6,9 cm já funciona), ganho alto (40 dB ou mais) e, se possível, perto de uma janela. Perto de
   rotas aéreas aparecem aviões em minutos; o alcance típico com antena simples é de 50 a 150 km.
2. **Navios**: só faz sentido perto do mar, de rios navegáveis ou lagos com embarcações; antena
   vertical para VHF marítimo (≈46 cm por elemento) no alto.
3. **Sensores**: quase sempre há algo em 433,92 MHz (termômetros de vizinhos, estações
   meteorológicas, sensores de pneu de carros passando). Use **Ocultar** para os que não são seus.
4. Se o AIS-catcher não abrir no Windows com a mensagem sobre o **Visual C++ Redistributable**,
   instale-o pelo endereço oficial da Microsoft mostrado na tela
   (<https://aka.ms/vc14/vc_redist.x64.exe>) e clique em “Verificar de novo”.
5. Para usar o SDR Studio como fonte de outro programa (ex.: Virtual Radar Server), ligue as
   saídas Beast/AVR/SBS em **Aviões → Ajustes**.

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
dongles, configuração, segurança, API, script do driver, decodificador Mode S/ADS-B com os
vetores de teste publicados, rastreador de aviões, sinais AIS e 433 MHz do simulador, servidor
rtl_tcp interno, processos externos, instalador de decodificadores), verificação de estilo
(ruff) e tipos (mypy), testes da interface (Vitest) e testes de ponta a ponta no Chromium com o
simulador (Playwright, com um decodificador falso no lugar do AIS-catcher e do rtl_433).
A integração contínua (GitHub Actions) roda tudo isso no Linux e no Windows, baixa o driver
rtl-sdr-blog e confere que a DLL carrega no Windows x64, e baixa o **AIS-catcher e o rtl_433
oficiais** e confere que eles decodificam os navios e sensores do simulador no Windows x64.

## Problemas comuns

| Mensagem | O que fazer |
| --- | --- |
| **Biblioteca do driver RTL-SDR … não encontrada** | Rode `python tools/baixar_driver.py` (ou `.\tools\dev.ps1 -Dongle`). |
| **Dongle não encontrado** / “Nenhum RTL-SDR encontrado” | Confira o cabo e a porta USB (evite hubs) e clique em “Procurar novamente” em Configurações. |
| **O Windows está usando o driver errado para o dongle** | Instale o WinUSB com o Zadig ([docs/driver-windows.md](docs/driver-windows.md)). |
| **O dongle está sendo usado por outro programa** | Feche SDR#, SDR++, dump1090, rtl_tcp etc. |
| **Não foi possível abrir a porta 8740** | Já existe um SDR Studio aberto? Ou rode com `--porta 8750`. |
| Sem som no navegador | Clique em “Ativar áudio” (o navegador exige um clique) e confira o volume. |
| **AIS-catcher / rtl_433 não está instalado** | Configurações → Decodificadores externos → Baixar e instalar (Windows) ou informe o caminho. |
| **… falta uma DLL no Windows — Visual C++ Redistributable** | Instale o runtime da Microsoft: <https://aka.ms/vc14/vc_redist.x64.exe>. |
| Nenhum avião aparece | Antena para 1090 MHz, ganho alto, perto da janela; confira em Configurações se o dongle certo está em uso. |
| Mapa cinza: “Sem acesso aos blocos do mapa” | Os mapas usam a internet (OpenStreetMap). Confira a conexão ou configure outro servidor em Configurações → Mapa. |
| Etiqueta “Dongle em uso” ao ligar uma aba | Com um dongle só, uma aba recebe por vez: confirme a transferência ou use um segundo dongle. |

Diagnóstico do driver: `python tools/verificar_driver.py` mostra se a DLL carrega e lista os
dongles. O registro do programa fica em **Configurações → Sobre → Ver registro**.

## Estrutura

```text
backend/            servidor Python (FastAPI) — DSP, dongles, decodificadores, API
  sdrstudio/
    dispositivo/    driver rtl-sdr, simulador, gerenciador (posse exclusiva dos dongles)
    dsp/            filtros, FFT, demoduladores (WFM+RDS, NFM, AM, SSB, CW), AGC, squelch
    sim/            gerador de sinais do simulador
    abas/           uma pasta por aba (receptor, avioes, navios, sensores, configuracoes)
    decodificadores/ catálogo, localizador, instalador, processos externos, rtl_tcp interno
    api/            sistema, sessão e eventos
  tests/            testes automatizados (pytest)
frontend/           interface (Svelte 5 + TypeScript + Vite)
  src/abas/         telas de cada aba
  src/lib/          áudio, espectro/cascata, mapa, gráficos, protocolo, estado
  tests/e2e/        testes de ponta a ponta (Playwright)
tools/              scripts: desenvolvimento, download do driver e dos decodificadores
docs/               documentação
```

Mais detalhes em [docs/arquitetura.md](docs/arquitetura.md) e, sobre os programas externos
(versões, endereços, SHA-256 e licenças), em [docs/decodificadores.md](docs/decodificadores.md).

## Licença

GPL-3.0-or-later (veja [LICENSE](LICENSE)). O driver rtl-sdr-blog e os decodificadores externos
(AIS-catcher: GPL-3.0; rtl_433: GPL-2.0) têm licenças próprias e são baixados das fontes
oficiais, nunca distribuídos junto. Mapas © colaboradores do OpenStreetMap; biblioteca de mapas
Leaflet (BSD-2-Clause).
