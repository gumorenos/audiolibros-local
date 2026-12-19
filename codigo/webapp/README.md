# Página de audiolibros

FastAPI + una sola página HTML. Escucha solo en 127.0.0.1:8610 (variable PORT para cambiarlo).
Sin identidad de Tailscale (no hay cabecera `X-Forwarded-For`) todos los accesos se tratan como usuario local sin límites.
Con Tailscale Serve por delante, cada persona ve solo sus libros y los límites del código aplican a quien no esté en `ADMIN_LOGINS` (archivo `.env`).
Variables: `GPU_LOCK` (candado de GPU), `OLLAMA_URL` (vacío = no hay Ollama que esperar).
