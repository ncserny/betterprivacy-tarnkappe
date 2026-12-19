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
        data[lang + '_words'].tofile(out / (lang + '.words'))
        data[lang + '_rows'].astype('<u4').tofile(out / (lang + '.rows'))
