"""Pack the existing NumPy vocabulary once at build time for Rust inference."""
from pathlib import Path
import numpy as np
import shutil
import sys

model = Path(__file__).resolve().parents[1] / 'tarnkappe' / 'model'
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
for name in ['tagger.int8.onnx', 'thresholds.json', 'LICENSE']:
    shutil.copy(model / name, out / name)
shutil.copy(model.parents[1] / 'NOTICE', out / 'NOTICE')
with np.load(model / 'vectors.npz') as data:
    assert data['langs'].tobytes() == b'en,de,fr,es'
    for lang in ['en', 'de', 'fr', 'es']:
        table = data[lang + '_table']
        assert table.shape == (20001, 300)
        table.astype('<f4').tofile(out / (lang + '.f32'))
        # One sorted byte buffer per language eliminates millions of heap strings.
        words = data[lang + '_words'].tobytes().split(b'\n')
        rows = data[lang + '_rows']
        assert len(words) == len(rows)
        order = sorted(range(len(words)), key=words.__getitem__)
        (out / (lang + '.lex')).write_bytes(b''.join(words[i] for i in order))
        index = np.empty((len(words), 2), dtype='<u4')
        index[:, 0] = np.cumsum([len(words[i]) for i in order])
        index[:, 1] = rows[order]
        index.tofile(out / (lang + '.idx'))
