"""Zip a verified Windows onedir build for a Preview release.
Requires manual approval of licensing and clean-machine smoke test first.
"""
from pathlib import Path
import hashlib
import sys
import zipfile

VERSION = 'v1.0.0'


def package(folder: Path, outdir: Path) -> Path:
    from verify_windows_bundle import verify
    problems = verify(folder)
    if problems:
        raise RuntimeError('Bundle is incomplete: ' + '; '.join(problems))
    outdir.mkdir(parents=True, exist_ok=True)
    dest = outdir / f'Weavien-{VERSION}-Windows-x64.zip'
    with zipfile.ZipFile(dest, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(folder.rglob('*')):
            if p.is_file() and not p.is_symlink():
                z.write(p, arcname=Path('Weavien') / p.relative_to(folder))
    with zipfile.ZipFile(dest) as z:
        assert z.testzip() is None
    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    (outdir / (dest.name + '.sha256')).write_text(f'{digest}  {dest.name}\n', encoding='utf-8')
    return dest


if __name__ == '__main__':
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('dist/Weavien')
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else Path('release')
    print(package(folder, target))
    print('Reminder: licensing review and real GGUF test are mandatory before uploading.')
