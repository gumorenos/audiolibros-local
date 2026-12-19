"""Arranque: solo 127.0.0.1:8610 (Tailscale Serve lo publica)."""
import os, uvicorn

os.chdir(os.path.dirname(os.path.abspath(__file__)))
uvicorn.run("app:app", host="127.0.0.1", port=int(os.environ.get("PORT", "8610")), log_level="info", proxy_headers=False)
