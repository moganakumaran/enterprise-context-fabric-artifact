"""Restore the exact prepared database from its committed compressed snapshot."""
from pathlib import Path
import gzip,hashlib,json,os,tempfile
ROOT=Path(__file__).resolve().parent
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def restore():
    target=ROOT/'data/transactions.sqlite'
    expected=json.loads((ROOT/'protocol_lock.json').read_text())['sha256']['data/transactions.sqlite']
    if target.exists():
        if sha(target)!=expected:raise RuntimeError('Existing database differs from the frozen protocol; nothing overwritten.')
        print('Frozen database already present and verified.');return
    archive=ROOT/'data/transactions.sqlite.gz'
    info=json.loads((ROOT/'data/prepared_snapshot.json').read_text())
    if sha(archive)!=info['compressed_sha256']:raise RuntimeError('Compressed snapshot checksum mismatch.')
    fd,name=tempfile.mkstemp(prefix='ecf-restore-',suffix='.tmp',dir=target.parent)
    tmp=Path(name)
    try:
        with os.fdopen(fd,'wb') as out,gzip.open(archive,'rb') as src:
            for chunk in iter(lambda:src.read(1024*1024),b''):out.write(chunk)
        if sha(tmp)!=expected:raise RuntimeError('Restored database does not match the frozen protocol.')
        # Link fails if another process created the destination; never overwrite it.
        os.link(tmp,target)
    finally:
        tmp.unlink(missing_ok=True)
    print('Restored and verified frozen database; no network or model calls used.')
if __name__=='__main__':restore()
