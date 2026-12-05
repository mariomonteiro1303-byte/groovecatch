#!/usr/bin/env python3
"""Instalador do programa local do GrooveCatch (Windows, Chrome e Edge).

Copia o host para %LOCALAPPDATA%\\GrooveCatch, cria um ambiente virtual com o yt-dlp
e registra o Native Messaging host no Chrome e no Edge (somente para o usuário atual).
Use --uninstall para remover tudo.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HOST_NAME = "com.groovecatch.host"
# ID fixo da extensão (vem da chave pública incluída no manifest.json da extensão).
EXTENSION_ID = "eejmagjfeambeecpbjdpiocecdflogni"
ROOT = Path(__file__).resolve().parent
INSTALL_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "GrooveCatch"
REGISTRY_PATHS = [
    rf"Software\Google\Chrome\NativeMessagingHosts\{HOST_NAME}",
    rf"Software\Microsoft\Edge\NativeMessagingHosts\{HOST_NAME}",
]


def build_manifest(launcher_path):
    return {
        "name": HOST_NAME,
        "description": "GrooveCatch: programa local com yt-dlp e FFmpeg",
        "path": str(launcher_path),
        "type": "stdio",
        "allowed_origins": [f"chrome-extension://{EXTENSION_ID}/"],
    }


def venv_python(install_dir):
    return install_dir / "venv" / "Scripts" / "python.exe"


def write_launcher(install_dir):
    launcher = install_dir / "host.bat"
    launcher.write_text(
        '@echo off\r\n"%~dp0venv\\Scripts\\python.exe" "%~dp0host\\groovecatch_host.py" %*\r\n',
        encoding="ascii",
    )
    return launcher


def register(manifest_path):
    import winreg
    for key_path in REGISTRY_PATHS:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(manifest_path))


def unregister():
    import winreg
    for key_path in REGISTRY_PATHS:
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key_path)
        except FileNotFoundError:
            pass


def install():
    if os.name != "nt":
        sys.exit("Este instalador cobre apenas o Windows nesta versão.")
    print("1/5 Copiando o programa local...")
    host_dir = INSTALL_DIR / "host"
    host_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "host" / "groovecatch_host.py", host_dir / "groovecatch_host.py")

    print("2/5 Criando o ambiente Python...")
    python = venv_python(INSTALL_DIR)
    if not python.exists():
        subprocess.check_call([sys.executable, "-m", "venv", str(INSTALL_DIR / "venv")])

    print("3/5 Instalando ou atualizando o yt-dlp...")
    subprocess.check_call([str(python), "-m", "pip", "install", "--upgrade", "--quiet",
                           "pip", "yt-dlp[default]"])

    print("4/5 Registrando no Chrome e no Edge...")
    launcher = write_launcher(INSTALL_DIR)
    manifest_path = INSTALL_DIR / f"{HOST_NAME}.json"
    manifest_path.write_text(json.dumps(build_manifest(launcher), indent=2), encoding="utf-8")
    register(manifest_path)

    print("5/5 Verificando as dependências...")
    result = subprocess.run([str(python), str(host_dir / "groovecatch_host.py"), "--selftest"],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(result.stdout.strip())

    print("\nInstalação concluída.")
    print("Próximo passo: abra chrome://extensions, ative o Modo do desenvolvedor,")
    print(f'clique em "Carregar sem compactação" e escolha a pasta: {ROOT / "extension"}')
    print(f"O ID da extensão deve ser: {EXTENSION_ID}")
    if result.returncode != 0:
        print("\nHá itens pendentes acima (ATENÇÃO). Instale-os e execute este instalador de novo.")


def uninstall():
    if os.name != "nt":
        sys.exit("Este instalador cobre apenas o Windows nesta versão.")
    unregister()
    shutil.rmtree(INSTALL_DIR, ignore_errors=True)
    print("Programa local removido. Remova a extensão em chrome://extensions.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uninstall", action="store_true", help="remove o programa local")
    args = parser.parse_args()
    uninstall() if args.uninstall else install()
