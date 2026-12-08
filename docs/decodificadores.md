# Decodificadores e programas externos

Algumas abas usam decodificadores consagrados, rodando como **subprocessos controlados pelo SDR
Studio**: ele inicia, para, guarda o registro das mensagens e reinicia sozinho se o programa
cair (esperas de 1, 2, 5, 10 e 30 s; depois de 5 quedas em 2 minutos, desiste e mostra o motivo).
No Windows, o subprocesso fica num *Job Object*: se o SDR Studio fechar, ele fecha junto.

O dongle continua sendo do SDR Studio. Os programas recebem o sinal por um **servidor rtl_tcp
interno** (só em `127.0.0.1`, porta aleatória, um cliente por vez). Isso evita depender da
entrada padrão, que alguns desses programas leem em modo texto no Windows. O servidor aceita
só os comandos de **frequência** e **taxa de amostragem**; ganho, PPM, AGC e bias-tee vêm do
cartão do dongle em **Configurações** e não podem ser mudados pelo programa externo.

## Fase 2 (em uso)

Versões, endereços e SHA-256 conferidos em **dezembro de 2026** nas páginas oficiais de
lançamento. O CI baixa os dois pacotes no Windows x64 e confere que eles decodificam os sinais
do simulador (`tools/baixar_decodificadores.py` + `pytest -k reais`).

| Aba | Programa | Versão | Pacote Windows x64 | SHA-256 | Licença |
| --- | --- | --- | --- | --- | --- |
| Navios | [AIS-catcher](https://github.com/jvde-github/AIS-catcher) | v0.71 | [`AIS-catcher.x64.zip`](https://github.com/jvde-github/AIS-catcher/releases/download/v0.71/AIS-catcher.x64.zip) (6.079.912 bytes) | `204f1902a352e7badbbdb72e7ee4ca331d322dcfe2bacf0ccb20c87db1a88b5b` | GPL-3.0-or-later |
| Sensores | [rtl_433](https://github.com/merbanan/rtl_433) | 25.12 | [`rtl_433-win-x64-25.12.zip`](https://github.com/merbanan/rtl_433/releases/download/25.12/rtl_433-win-x64-25.12.zip) (1.806.689 bytes) | `ed42651d2a2a94f6419f7675955bd65449d8247e27822c65c363595b715b7de6` | GPL-2.0-or-later |

Como cada um é chamado:

```text
AIS-catcher -t 127.0.0.1 <porta> -o 5 [opções extras]
    → pede 288 kS/s em 162 MHz pelo rtl_tcp; -o 5 = JSON completo, uma linha por mensagem

rtl_433_64bit_static.exe -d rtl_tcp:127.0.0.1:<porta> -f 433.92M [-f 315M -H 60]
        -s 250000 -Y autolevel -M level -M protocol -F json -F log
        [-F mqtt://host:porta,retain=0,base=<tópico>[,user=…,pass=…]] [opções extras]
    → JSON uma linha por pacote; -Y autolevel pega sinais fracos (o limiar padrão é −12 dBFS)
```

Observações:

- **AIS-catcher precisa do Microsoft Visual C++ Redistributable (x64)**: o pacote oficial traz
  as outras DLLs, mas não `MSVCP140.dll`/`VCRUNTIME140.dll`. Sem o runtime, o Windows não abre o
  programa (código 0xC0000135); o SDR Studio reconhece esse caso e mostra o endereço permanente
  da Microsoft para o runtime mais recente: <https://aka.ms/vc14/vc_redist.x64.exe>.
- Do pacote do rtl_433 usamos o `rtl_433_64bit_static.exe`, que não depende de DLLs.
- Onde ficam: `%LOCALAPPDATA%\SDR Studio\decodificadores\<programa>\` (ou na pasta de dados
  do modo portátil), com um `VERSAO-SDR-STUDIO.txt` que registra a origem e o SHA-256.

### Instalação pelo assistente (Configurações → Decodificadores externos)

1. O SDR Studio procura, nesta ordem: o caminho que você escolheu, a pasta onde ele mesmo
   instalou e o `PATH` do sistema. A versão é lida rodando o programa (`-h` / `-V`).
2. **Baixar e instalar** (só no Windows x64, e só no próprio computador — não pelo celular):
   mostra endereço, tamanho, SHA-256 e licença antes de começar; baixa do GitHub oficial; recusa
   o arquivo se o SHA-256 não bater; extrai protegendo contra caminhos maliciosos no zip
   (*zip slip*) e limite de tamanho; confere que o executável é x64; troca a pasta antiga pela
   nova só no fim.
3. **Usar outro executável…**: aceita um arquivo ou uma pasta e opções extras para a linha de
   comando. Também só no próprio computador, porque define o que é executado. Pelo `PATCH
   /api/config` genérico essa parte da configuração não pode ser mudada.
4. No Linux/macOS: instale pela distribuição (ex.: `sudo apt install rtl-433`) ou compile, e
   informe o caminho se não estiver no `PATH`.

Pela linha de comando (útil para o CI ou sem interface):

```text
python tools/baixar_decodificadores.py --destino PASTA [--so ais-catcher|rtl_433]
```

### Aviões: decodificador próprio

A aba Aviões **não usa programa externo**. O SDR Studio tem um decodificador de Mode S/ADS-B
em Python/numpy (2 MS/s): detecção de preâmbulo vetorizada, CRC-24 com correção de 1 bit nas
mensagens DF17/18, CPR global e local, altitude em código Gillham, indicativo, velocidade,
squawk e estados de emergência. Ele é conferido com os vetores de teste publicados em
*The 1090 MHz Riddle* e com o ADS-B gerado pelo simulador.

Isso evita mais um download e uma dependência só de Windows. Quem já roda um **dump1090 ou
readsb** (por exemplo num Raspberry Pi) pode usá-lo como fonte pela rede:

| Formato | Porta usual | Entrada (Aviões → Ajustes → Rede) | Saída do SDR Studio |
| --- | --- | --- | --- |
| Beast (binário) | 30005 | sim | sim |
| AVR (texto, `*8D…;`) | 30002 | sim | sim |
| SBS / BaseStation | 30003 | sim (sem decodificar de novo) | sim |

As saídas servem para Virtual Radar Server, PlanePlotter e similares. Elas escutam só em
`127.0.0.1`, ou na rede local quando o acesso pela rede está ligado.

## Fase 3 (planejado — será conferido de novo no início da fase)

| Aba | Programa | Versão vista em dez/2026 | Como recebe o sinal | Licença |
| --- | --- | --- | --- | --- |
| Satélites | SatDump | 1.2.2 | gravação de baseband | GPL-3.0 |
| Satélites | skyfield (biblioteca Python) | 1.55 | previsão de passagens com TLE | MIT |
| Radiossondas | decodificadores RS (rs1729) | código atual | áudio FM demodulado | GPL-3.0 |
| APRS | Dire Wolf | 1.8.1 | áudio NFM 145,570 MHz | GPL-2.0 |
| HF digital | WSJT-X (`jt9`, `wsprd`) | 3.0.x | áudio USB em janelas de 15 s / 2 min | GPL-3.0 |

- **Satélites meteorológicos**: os NOAA 15, 18 e 19 (APT) foram desativados em 2025. A aba
  Satélites foca nos **Meteor-M N2-3 e N2-4** (LRPT digital, 137 MHz), decodificados pelo
  SatDump.
- Nenhum programa de decodificação de comunicações privadas será integrado (veja
  [legal.md](legal.md)).
