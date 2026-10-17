"""Verify the committed release inventory without network or model access."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def main():
    manifest = json.loads((ROOT / 'RELEASE_MANIFEST.json').read_text())
    failed = []
    for name, expected in manifest['files'].items():
        path = ROOT / name
        if not path.is_file():
            failed.append(name + ': missing')
        elif hashlib.sha256(path.read_bytes()).hexdigest() != expected['sha256']:
            failed.append(name + ': checksum mismatch')
    if failed:
        raise RuntimeError('\n'.join(failed))
    print(f"Verified {len(manifest['files'])} release files.")

if __name__ == '__main__':
    main()
