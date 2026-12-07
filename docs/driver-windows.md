# Driver do RTL-SDR Blog V4 no Windows

São duas peças diferentes, e as duas são necessárias:

| Peça | O que é | Como instalar |
| --- | --- | --- |
| **Driver USB WinUSB** | Faz o Windows entregar o dongle para programas de rádio (e não para o driver de TV digital que ele instala sozinho). | Uma vez, com o **Zadig** (abaixo). |
| **Biblioteca rtl-sdr-blog** (`rtlsdr.dll`) | Conversa com o chip do dongle. O V4 (tuner R828D) precisa da versão do rtl-sdr-blog; a librtlsdr antiga (osmocom) não sintoniza direito com ele. | `python tools/baixar_driver.py` (ou `.\tools\dev.ps1 -Dongle`). O instalador da fase 6 já trará a DLL. |

## 1. Instalar o WinUSB com o Zadig

Versão atual do Zadig: **2.9** (13/06/2024), de <https://zadig.akeo.ie/>. Não precisa instalar:
é um único `.exe`.

1. Conecte o RTL-SDR Blog V4 em uma porta USB (de preferência direto no computador).
   Não instale o CD/driver de “TV digital” se o Windows oferecer.
2. Abra o Zadig (ele pede permissão de administrador).
3. Menu **Options → List All Devices** (marque).
4. Na lista, escolha **Bulk-In, Interface (Interface 0)**.
   - Confira o **USB ID: `0BDA 2838`**. Se aparecer “Interface 1”, não é essa.
   - **Cuidado:** não escolha teclado, mouse, fone ou outro dispositivo — trocar o driver deles
     faz com que parem de funcionar.
5. No campo à direita da seta verde, deixe **WinUSB** e clique em **Replace Driver** (ou
   **Install Driver**). Aguarde a mensagem de sucesso.
6. Desconecte e reconecte o dongle.

Se você usar mais de um dongle, repita para cada um (cada um aparece como um “Bulk-In,
Interface (Interface 0)”). Se trocar o dongle de porta USB, o Windows pode pedir o Zadig
de novo.

O mesmo WinUSB também é o que o **modo navegador** (WebUSB, fase 5) usa — não há passo extra.

## 2. Baixar a biblioteca rtl-sdr-blog

Na pasta do projeto:

```powershell
backend\.venv\Scripts\python.exe tools\baixar_driver.py
```

O script:

- baixa o `Release.zip` da versão **V1.4.1** do rtl-sdr-blog
  (<https://github.com/rtlsdrblog/rtl-sdr-blog/releases>), a mais recente e marcada como
  “Latest” em dezembro/2026;
- confere o **SHA-256** (`33d843f8…b88ea5`, o mesmo publicado na página da release);
- confere que a `rtlsdr.dll` é **x64** (o zip traz versões x86 e x64; o Python do SDR Studio é
  64 bits);
- copia a DLL e as ferramentas `rtl_*.exe` (64 bits) para `backend\driver\` e grava
  `VERSAO.txt`.

A V1.4.1 já traz a libusb embutida na DLL (não precisa de `libusb-1.0.dll`) e só depende do
runtime UCRT, que vem no Windows 10 e 11. Se o download dela falhar, o script tenta a
**v1.3.6** (alternativa conferida da mesma forma).

Sem internet no computador? Baixe o `Release.zip` em outro lugar e rode:

```powershell
backend\.venv\Scripts\python.exe tools\baixar_driver.py --arquivo C:\caminho\Release.zip
```

## 3. Conferir

```powershell
backend\.venv\Scripts\python.exe tools\verificar_driver.py
```

Deve mostrar “Biblioteca carregada” e o dongle com o número de série. No SDR Studio, em
**Configurações → Dongles**, o botão **Testar comunicação** deve mostrar **tuner R828D**.

As ferramentas do rtl-sdr-blog também ajudam a diagnosticar (com o SDR Studio fechado). O
`rtl_test` mostra o dongle e o tuner encontrados e fica lendo amostras, avisando se alguma se
perde; pare com **Ctrl+C**:

```powershell
backend\driver\rtl_test.exe
```

## Problemas e soluções

| Sintoma | Causa provável | Solução |
| --- | --- | --- |
| “O Windows está usando o driver errado para o dongle” | Driver de TV ou nenhum driver | Zadig → WinUSB na Interface 0. |
| “Dongle não encontrado” | Cabo, porta, hub sem energia | Outra porta USB, sem hub; “Procurar novamente”. |
| “O dongle está sendo usado por outro programa” | SDR#, SDR++, rtl_tcp… abertos | Feche o outro programa. |
| “Biblioteca do driver RTL-SDR … não encontrada” | Falta `backend\driver\rtlsdr.dll` | `tools\baixar_driver.py`. |
| Frequência deslocada alguns kHz | Correção PPM | O V4 tem TCXO: use PPM 0 a 2 em Configurações. |
| Muitas estações “fantasma” em FM | Ganho alto demais | Reduza o ganho do tuner. |

## Voltar ao driver original

No Gerenciador de Dispositivos, clique com o botão direito no dongle → **Desinstalar
dispositivo** → marque “Tentar remover o driver” → reconecte o dongle.
