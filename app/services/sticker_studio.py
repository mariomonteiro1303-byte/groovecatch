"""Exportações locais da prova de conceito Sticker Studio v0.1."""

import argparse
from pathlib import Path
import subprocess
import tempfile


DURATIONS = (3, 5, 10)
SQUARE = (
    "scale=512:512:force_original_aspect_ratio=decrease:force_divisible_by=2,"
    "pad=512:512:(ow-iw)/2:(oh-ih)/2"
)


def _export(output, arguments):
    # Mantém arquivos incompletos fora da pasta de destino até o FFmpeg finalizar.
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        temporary = Path(directory) / output.name
        command = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", *arguments, str(temporary)]
        try:
            subprocess.run(command, check=True, capture_output=True, timeout=60)
        except FileNotFoundError as exc:
            raise ValueError("FFmpeg não encontrado no sistema.") from exc
        except subprocess.TimeoutExpired as exc:
            raise ValueError("O FFmpeg excedeu o tempo de processamento.") from exc
        except subprocess.CalledProcessError as exc:
            raise ValueError("Não foi possível exportar. Verifique os arquivos de origem.") from exc
        if not temporary.is_file() or not temporary.stat().st_size:
            raise ValueError("O FFmpeg não gerou um arquivo válido.")
        temporary.replace(output)
    return output


def compose_mp4(visual, audio, directory, seconds, *, animated=False):
    """Combina mídia visual e som em um MP4 quadrado, cortado à duração pedida."""
    if seconds not in DURATIONS:
        raise ValueError("Escolha duração de 3, 5 ou 10 segundos.")
    name = "animacao" if animated else "imagem"
    # Repetir a entrada visual e preencher o áudio evita encurtar o MP4.
    return _export(directory / f"{name}-{seconds}s.mp4", [
        "-stream_loop", "-1", "-i", str(visual), "-i", str(audio),
        "-map", "0:v:0", "-map", "1:a:0", "-t", str(seconds),
        "-vf", f"fps=30,{SQUARE},setsar=1", "-af", "apad",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast",
        "-c:a", "aac", "-ar", "48000", "-ac", "1", "-b:a", "128k",
        "-movflags", "+faststart",
    ])


def export_still(visual, directory, *, webp=False):
    """Exporta um quadro com transparência preservada no preenchimento."""
    name = "figurinha.webp" if webp else "imagem.png"
    codec = ["-c:v", "libwebp", "-quality", "80"] if webp else ["-c:v", "png"]
    return _export(directory / name, [
        "-i", str(visual), "-map", "0:v:0", "-frames:v", "1",
        "-vf", f"format=rgba,{SQUARE}:color=black@0,setsar=1",
        *codec,
    ])


def export_audio(audio, directory, seconds):
    """Prepara o áudio separado para tentativa de importação manual."""
    if seconds not in DURATIONS:
        raise ValueError("Escolha duração de 3, 5 ou 10 segundos.")
    return _export(directory / f"audio-{seconds}s.wav", [
        "-i", str(audio), "-map", "0:a:0", "-af", "apad", "-t", str(seconds),
        "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "1",
    ])


def main():
    parser = argparse.ArgumentParser(description="Sticker Studio v0.1 · exportação experimental")
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--animation", required=True, type=Path)
    parser.add_argument("--audio", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    for source in (args.image, args.animation, args.audio):
        if not source.is_file():
            parser.error("Cada entrada deve apontar para um arquivo local.")
    try:
        # Uma pasta nova evita sobrescrever os arquivos originais ou outro experimento.
        args.output.mkdir(parents=True)
        for seconds in DURATIONS:
            print(compose_mp4(args.image, args.audio, args.output, seconds))
            print(compose_mp4(args.animation, args.audio, args.output, seconds, animated=True))
            print(export_audio(args.audio, args.output, seconds))
        print(export_still(args.image, args.output))
        print(export_still(args.image, args.output, webp=True))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Sticker Studio: {exc}\n")


if __name__ == "__main__":
    main()
