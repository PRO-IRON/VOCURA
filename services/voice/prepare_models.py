"""Prepare pinned worker models once. Runtime inference works offline."""
import argparse
import hashlib
import os
import shutil
import urllib.request
from pathlib import Path

ROOT = Path(os.getenv('VOCURA_SPEECH_MODELS', '.runtime/speech-models'))
WHISPER = 'https://huggingface.co/Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120'
PIPER = 'https://huggingface.co/rhasspy/piper-voices/resolve/3aa81dc90fa03bbac332095ba85e1f705d495d13'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fetch(url, destination, checksum=None):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if checksum and destination.exists() and digest(destination) == checksum:
        return
    temporary = destination.with_suffix(destination.suffix + '.part')
    with urllib.request.urlopen(url, timeout=120) as response, temporary.open('wb') as out:
        shutil.copyfileobj(response, out)
    if checksum and digest(temporary) != checksum:
        raise ValueError(f'Checksum failed for {destination.name}')
    temporary.replace(destination)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--piper-only', action='store_true', help='Skip Whisper for an explicitly configured cloud recognizer.')
    group.add_argument('--with-whisper', action='store_true', help=argparse.SUPPRESS)
    if not parser.parse_args().piper_only:
        for name in ('config.json', 'tokenizer.json', 'vocabulary.txt', 'model.bin'):
            fetch(f'{WHISPER}/{name}', ROOT / 'whisper-small' / name,
                  '3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671' if name == 'model.bin' else None)
    for folder, name, checksum in [
        ('en/en_US/lessac/medium', 'en_US-lessac-medium', '5efe09e69902187827af646e1a6e9d269dee769f9877d17b16b1b46eeaaf019f'),
        ('hi/hi_IN/pratham/medium', 'hi_IN-pratham-medium', '169964b0871667f6793416d4b35e97357a68ba1ad01df8580c28048989ee7693'),
    ]:
        for ext in ('.onnx', '.onnx.json'):
            fetch(f'{PIPER}/{folder}/{name}{ext}', ROOT / (name + ext), checksum if ext == '.onnx' else None)
        fetch(f'{PIPER}/{folder}/MODEL_CARD', ROOT / (name + '-MODEL_CARD.txt'))
    print(f'Local speech models ready in {ROOT}')
