# GrooveCatch para Chrome (protótipo 0.1)

Extensão do Chrome que baixa e converte a mídia da aba atual usando o **yt-dlp** e o **FFmpeg** instalados no seu próprio computador. A extensão não executa esses programas sozinha: ela conversa, por Native Messaging, com um pequeno programa local (o "host") que faz o trabalho a partir do seu IP.

```
Extensão (popup + service worker)  <->  Native Messaging  <->  host Python (yt-dlp + FFmpeg)  ->  Downloads/GrooveCatch
```

## Requisitos (Windows)

1. **Python 3.9 ou mais novo**, com o comando `py` ou `python` no PATH.
2. **FFmpeg**: `winget install Gyan.FFmpeg` (ou coloque `ffmpeg.exe` em `%LOCALAPPDATA%\GrooveCatch\host\bin`).
3. **Deno**: `winget install DenoLand.Deno`. O yt-dlp usa um runtime JavaScript para resolver os desafios do YouTube; sem ele, alguns vídeos falham.

## Instalação

1. Extraia o ZIP em uma pasta fixa (a pasta `extension` precisa continuar nela).
2. Dê dois cliques em `install_windows.bat`. Ele copia o host para `%LOCALAPPDATA%\GrooveCatch`, cria o ambiente Python, instala o yt-dlp, registra o host no Chrome e no Edge e mostra uma verificação das dependências.
3. Abra `chrome://extensions`, ative o **Modo do desenvolvedor**, clique em **Carregar sem compactação** e escolha a pasta `extension`.
4. Confira se o ID da extensão é `eejmagjfeambeecpbjdpiocecdflogni`. Esse ID é fixo (vem da chave no `manifest.json`) e o instalador autoriza apenas ele.
5. Feche e abra o Chrome uma vez.

## Uso

Abra a página de um vídeo do YouTube (ou uma faixa do SoundCloud), clique no ícone do GrooveCatch, escolha o formato e clique em **Baixar**. Os arquivos ficam em `Downloads\GrooveCatch`. Você pode fechar o popup: os downloads continuam e o progresso reaparece quando ele for reaberto.

Formatos: MP3, M4A, WAV, MP4 até 1080p, 720p ou 480p. Nesta versão, só vídeos e faixas individuais (playlists e canais são recusados; em links com `list=`, só o vídeo é baixado).

## Problemas comuns

| O que aparece no popup | O que fazer |
|---|---|
| "Programa local não encontrado" | Execute `install_windows.bat` e feche e abra o Chrome. |
| "O Chrome bloqueou o acesso ao programa local" | O ID da extensão não é o esperado. Recarregue a pasta `extension` sem trocar a chave e rode o instalador de novo. |
| "Falta instalar: FFmpeg" ou "yt-dlp" | Instale o item e execute o instalador de novo. |
| "O YouTube limitou as requisições (HTTP 429)" | Aguarde alguns minutos. Evite muitos downloads em sequência. |
| "O YouTube pediu uma verificação anti-robô" | Tente mais tarde. O host não usa cookies nem proxies. |
| Falha ao baixar após funcionar por semanas | Atualize o yt-dlp executando `install_windows.bat` de novo. |

Logs do host: `%LOCALAPPDATA%\GrooveCatch\logs\host.log`. Para testar as dependências à mão: `%LOCALAPPDATA%\GrooveCatch\venv\Scripts\python.exe %LOCALAPPDATA%\GrooveCatch\host\groovecatch_host.py --selftest`.

## Desinstalar

Execute `uninstall_windows.bat` e remova a extensão em `chrome://extensions`.

## Edge e Firefox

- **Edge:** o instalador já registra o host. Carregue a mesma pasta `extension` em `edge://extensions` (Modo do desenvolvedor).
- **Firefox:** próxima etapa. Muda o manifesto da extensão (`browser_specific_settings.gecko.id`), o manifesto do host (`allowed_extensions` no lugar de `allowed_origins`) e a chave de registro (`Software\Mozilla\NativeMessagingHosts`).

## Segurança

O host nunca executa comandos recebidos. Ele só aceita links `https` de YouTube e SoundCloud, só os formatos da lista, grava apenas em `Downloads\GrooveCatch` e só abre caminhos dentro dessa pasta. O Chrome entrega mensagens ao host somente para a extensão cujo ID está no manifesto do host.

## Estado do protótipo

- Testado: protocolo do host, validação de links, opções do yt-dlp, fluxo de progresso, conclusão, cancelamento e erros (com um yt-dlp simulado), IDs e manifestos. Rode `python -m unittest discover -s tests -v`.
- **Não testado:** execução no Chrome real, instalação no Windows e download real do YouTube. O primeiro teste de ponta a ponta é na sua máquina.
- **Distribuição:** a Chrome Web Store costuma recusar extensões que baixam do YouTube, então por ora a instalação é manual (modo do desenvolvedor). O baixar de plataformas continua sujeito aos termos delas e aos direitos autorais: use com conteúdo seu, com licença livre ou com autorização.
