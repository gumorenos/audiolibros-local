"""Descarga un repo de Hugging Face en una versión fija. Se puede cortar y repetir: reanuda lo que falte.
Uso: bajar.py REPO REVISION DESTINO"""
import sys, time
from huggingface_hub import snapshot_download

repo, rev, dest = sys.argv[1:4]
for intento in range(1, 6):
    try:
        snapshot_download(repo_id=repo, revision=rev, local_dir=dest, max_workers=4)
        break
    except Exception as e:
        print(f"  descarga interrumpida ({e!r:.120}); reintento {intento}/5", flush=True)
        time.sleep(10 * intento)
else:
    sys.exit(f"No se pudo descargar {repo}")
