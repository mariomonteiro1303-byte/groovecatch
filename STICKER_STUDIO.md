# Sticker Studio v0.1

A prova de conceito usa o FFmpeg e o FFprobe do GrooveCatch. Execute na raiz do projeto com esses programas no PATH. Use entradas locais próprias ou autorizadas e indique uma pasta de saída nova.

```powershell
python -m app.services.sticker_studio --image imagem.png --animation animacao.mp4 --audio audio.wav --output sticker-poc
python -m pytest -q
```

| Experimento | Arquivos | O que validar |
|---|---|---|
| 01 | `imagem-{3,5,10}s.mp4` | Imagem estática com áudio em MP4 |
| 02 | `animacao-{3,5,10}s.mp4` | Animação repetida com áudio em MP4 |
| 03 | `imagem.png` e `audio-{3,5,10}s.wav` | Arquivos separados para tentativa manual de importação |
| 04 | `figurinha.webp` | WebP estático de 512 × 512 com transparência no preenchimento |

Os MP4 usam H.264, AAC mono em 48 kHz com alvo de 128 kbps, 30 FPS, YUV420P e Faststart. O áudio mais curto é completado com silêncio. São parâmetros do experimento.

## Validação no celular

Teste os arquivos em iOS e Android e anote a versão do WhatsApp, quais entradas o editor aceita e como cada mídia é enviada. Registre separadamente se o arquivo chegou como vídeo, figurinha sem som ou figurinha sonora. A exportação dos arquivos é validada localmente. A importação e o envio pelo WhatsApp ainda estão pendentes.

Referências de produto e compatibilidade: [StikSound v1.2.0](https://github.com/SilverFeit/StikSound/releases/tag/v1.2.0) e [discussão sobre API de figurinhas sonoras](https://github.com/WhatsApp/stickers/issues/1163).
