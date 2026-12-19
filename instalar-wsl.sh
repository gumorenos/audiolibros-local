#!/usr/bin/env bash
# Instalador del pipeline de audiolibros dentro de Ubuntu (WSL2). Seguro de repetir: cada paso terminado deja una marca
# en $ROOT/.hecho y se salta; las descargas se reanudan. Ctrl+C y volver a lanzar siempre es válido.
# Variables: AUDIOLIBROS_HOME (destino, por defecto ~/audiolibros), SOLO="kokoro supertonic ..." (solo esos motores),
#            SIN_PRUEBA=1 (no probar cada motor al final), AUDIOLIBROS_TEST=1 (en Linux normal: sin WSL ni Docker).
set -uo pipefail
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${AUDIOLIBROS_HOME:-$HOME/audiolibros}"
TEST="${AUDIOLIBROS_TEST:-0}"
TODOS="kokoro supertonic qwen3 voxcpm fish15 styletts2 alltalk"
MOTORES="${SOLO:-$TODOS}"
GB_NECESARIOS="${GB_NECESARIOS:-100}"
mkdir -p "$ROOT/.hecho" "$ROOT/venvs" "$ROOT/models" "$ROOT/pipcache"
exec > >(tee -a "$ROOT/instalacion.log") 2>&1
export PIP_CACHE_DIR="$ROOT/pipcache" PIP_DISABLE_PIP_VERSION_CHECK=1 HF_HOME="$ROOT/hf" PATH="/usr/lib/wsl/lib:$PATH"
FALLOS=()

di()  { printf '\n\033[1m== %s\033[0m\n' "$*"; }
muere() { echo "ERROR: $*" >&2; exit 1; }
usa() { [[ " $MOTORES " == *" $1 "* ]]; }
# paso NOMBRE comando...: salta si ya se hizo; si falla, no deja marca
paso() { local n="$1"; shift; [ -e "$ROOT/.hecho/$n" ] && { echo "  (ya hecho: $n)"; return 0; }; "$@" && touch "$ROOT/.hecho/$n"; }
reintenta() { local i; for i in 1 2 3 4; do "$@" && return 0; echo "  falló, reintento $i/4 en 15 s…"; sleep 15; done; return 1; }
venv_con() { # venv_con NOMBRE LOCK: crea el entorno y le instala exactamente las versiones del lock
  [ -x "$ROOT/venvs/$1/bin/python" ] || python3 -m venv "$ROOT/venvs/$1" || return 1
  reintenta "$ROOT/venvs/$1/bin/pip" install -r "$AQUI/lock/$2.txt" || return 1
}
bajar() { "$ROOT/venvs/tools/bin/python" "$AQUI/bajar.py" "$@"; }

# ---------- 0. comprobaciones ----------
di "Comprobando el equipo"
if [ "$TEST" != 1 ]; then
  grep -qi microsoft /proc/version || muere "Esto debe correr dentro de Ubuntu en WSL2 (usa INSTALAR.bat)."
fi
[ "$(python3 -c 'import sys;print("%d.%d"%sys.version_info[:2])')" = "3.12" ] || muere "Hace falta Ubuntu 24.04 (Python 3.12)."
command -v nvidia-smi >/dev/null || muere "No veo la tarjeta NVIDIA desde Ubuntu. Actualiza el driver de Windows (nvidia.com/drivers) y reinicia."
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader || muere "nvidia-smi no funciona."
SMI="$(nvidia-smi)"; grep -qE 'CUDA Version: (1[3-9]|[2-9][0-9])\.' <<<"$SMI" || muere "El driver es viejo (hace falta CUDA 13, driver 580 o superior). Actualízalo en nvidia.com/drivers y reinicia."
LIBRES=$(df -BG --output=avail "$ROOT" | tail -1 | tr -dc 0-9)
echo "Espacio libre: ${LIBRES} GB (se necesitan unos ${GB_NECESARIOS} GB durante la instalación; al terminar quedan ocupados unos 75 GB)"
[ "$LIBRES" -ge "$GB_NECESARIOS" ] || [ -e "$ROOT/.hecho/disco-ok" ] || muere "No hay espacio suficiente. Libera disco en Windows (el disco virtual de Ubuntu crece solo) y repite."
touch "$ROOT/.hecho/disco-ok"
for m in $MOTORES; do [[ " $TODOS " == *" $m "* ]] || muere "Motor desconocido: $m"; done

# ---------- 1. paquetes del sistema ----------
di "Paquetes de Ubuntu (pedirá tu contraseña de Ubuntu)"
apt_basico() { sudo apt-get update && sudo DEBIAN_FRONTEND=noninteractive apt-get install -y python3-venv python3-pip git ffmpeg espeak-ng libsndfile1 build-essential portaudio19-dev libsox-dev curl ca-certificates gnupg rsync; }
if [ "$TEST" = 1 ]; then for c in git ffmpeg rsync curl; do command -v $c >/dev/null || muere "Falta $c"; done; else paso apt apt_basico || muere "Falló apt."; fi

# ---------- 2. herramientas, pipeline y página ----------
di "Pipeline y página web"
hacer_tools() { python3 -m venv "$ROOT/venvs/tools" && reintenta "$ROOT/venvs/tools/bin/pip" install huggingface_hub==0.36.2; }
paso tools hacer_tools || muere "Falló pip (herramientas)."
mkdir -p "$ROOT/app"
rsync -a --exclude data --exclude config/default.yaml "$AQUI/codigo/" "$ROOT/app/"          # el código se actualiza; tus libros (data/) no se tocan
mkdir -p "$ROOT/app/data/input"
sed "s#@ROOT@#$ROOT#g" "$AQUI/codigo/config/default.yaml.in" > "$ROOT/app/config/default.yaml"
hacer_pipeline() { [ -x "$ROOT/app/.venv/bin/python" ] || python3 -m venv "$ROOT/app/.venv"; reintenta "$ROOT/app/.venv/bin/pip" install -r "$AQUI/lock/pipeline.txt" && "$ROOT/app/.venv/bin/pip" install --no-deps -e "$ROOT/app"; }
paso pipeline hacer_pipeline || muere "Falló el pipeline."
paso web venv_con web web || muere "Falló el entorno de la página."

# ---------- 3. motores ----------
instalar_kokoro() { venv_con kokoro kokoro && "$ROOT/venvs/tools/bin/python" -c "from huggingface_hub import snapshot_download as s; s('hexgrad/Kokoro-82M', revision='f3ff3571791e39611d31c381e3a41a3af07b4987')"; }   # va a la caché HF_HOME
instalar_supertonic() { venv_con supertonic supertonic && bajar Supertone/supertonic-3 3cadd1ee6394adea1bd021217a0e650ede09a323 "$ROOT/models/supertonic-3"; }
instalar_qwen3() { venv_con qwen3 qwen3 && \
  bajar Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice 85e237c12c027371202489a0ec509ded67b5e4b5 "$ROOT/models/Qwen3-TTS-12Hz-0.6B-CustomVoice" && \
  bajar Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign 5ecdb67327fd37bb2e042aab12ff7391903235d3 "$ROOT/models/Qwen3-TTS-12Hz-1.7B-VoiceDesign" && \
  bajar Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice 0c0e3051f131929182e2c023b9537f8b1c68adfe "$ROOT/models/Qwen3-TTS-12Hz-1.7B-CustomVoice"; }
instalar_voxcpm() { venv_con voxcpm voxcpm && bajar openbmb/VoxCPM2 7936080b41163874f38610f46f438e2c0757f9fd "$ROOT/models/VoxCPM2"; }
instalar_fish15() {
  venv_con fish15 fish15 || return 1
  [ -d "$ROOT/fish-speech/.git" ] || git clone https://github.com/fishaudio/fish-speech.git "$ROOT/fish-speech" || return 1
  ( cd "$ROOT/fish-speech" && git checkout -q 58046eaa1a4cefb0c8cc3a3a667b34186ea02dde && \
    { git apply --check "$AQUI/lock/fish15-parche.diff" 2>/dev/null && git apply "$AQUI/lock/fish15-parche.diff"; true; } ) || return 1   # torchaudio nuevo ya no tiene list_audio_backends
  "$ROOT/venvs/fish15/bin/pip" install --no-deps -e "$ROOT/fish-speech" && \
  bajar fishaudio/fish-speech-1.5 275a984d33c33659e39eed41ff5bcd6e67517f4c "$ROOT/models/fish-speech-1_5"
}
instalar_styletts2() { venv_con styletts2 styletts2; }          # sus modelos se bajan solos en la primera prueba
instalar_alltalk() {
  local G=3d4b94be7db38c0f2084125dc4c30fec2c5fb404 R=https://raw.githubusercontent.com/erew123/alltalk_tts
  mkdir -p "$ROOT/alltalk/voices" "$ROOT/alltalk/models"
  reintenta curl -fsSL "$R/$G/dockerconfig.json" -o "$ROOT/alltalk/dockerconfig.json" && \
  reintenta curl -fsSL "$R/$G/voices/female_01.wav" -o "$ROOT/alltalk/voices/female_01.wav" && \
  bajar coqui/XTTS-v2 v2.0.2 "$ROOT/alltalk/models/xttsv2_2.0.2" || return 1
  [ "$TEST" = 1 ] && { echo "  (modo prueba: sin Docker)"; return 0; }
  if ! command -v docker >/dev/null; then
    sudo apt-get install -y docker.io || return 1
  fi
  if ! dpkg -s nvidia-container-toolkit >/dev/null 2>&1; then
    curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --yes --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg && \
    curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#' | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list >/dev/null && \
    sudo apt-get update && sudo apt-get install -y nvidia-container-toolkit && sudo nvidia-ctk runtime configure --runtime=docker || return 1
  fi
  sudo usermod -aG docker "$USER"
  echo "$USER ALL=(root) NOPASSWD: /usr/sbin/service docker start" | sudo tee /etc/sudoers.d/audiolibros-docker >/dev/null && sudo chmod 440 /etc/sudoers.d/audiolibros-docker
  sudo service docker restart && sleep 5
  echo "  Bajando la imagen de AllTalk (unos 15 GB; si se corta, repite y sigue)…"
  reintenta sudo docker pull erew123/alltalk_tts@sha256:d73653428fa6efc71ec36846fb19a62e446dfac09af727327ca47372162b4082
}
for m in $MOTORES; do
  di "Motor: $m"
  paso "motor-$m" "instalar_$m" || { echo "  >> $m NO se pudo instalar (el resto sigue)."; FALLOS+=("$m"); }
done

# ---------- 4. arranque ----------
cat > "$ROOT/iniciar.sh" <<EOS
#!/usr/bin/env bash
# Arranca la página en http://localhost:8610 (déjala abierta mientras la uses; Ctrl+C la para).
export HF_HOME="$ROOT/hf" GPU_LOCK="$ROOT/gpu.lock" OLLAMA_URL= PATH="/usr/lib/wsl/lib:\$PATH"
[ -x /usr/bin/docker ] && sudo -n service docker start >/dev/null 2>&1
cd "$ROOT/app/webapp"
CMD="$ROOT/venvs/web/bin/python serve.py"
if [ -x /usr/bin/docker ] && getent group docker | grep -qw "\$USER"; then exec sg docker -c "\$CMD"; else exec \$CMD; fi
EOS
chmod +x "$ROOT/iniciar.sh"

# ---------- 5. prueba de cada motor ----------
probar() { # probar MOTOR: texto corto -> wav; marca si sale audio
  local m="$1" d="$ROOT/prueba" lang=es out
  [ "$m" = styletts2 ] && lang=en
  mkdir -p "$d"; [ "$lang" = en ] && echo "CHAPTER I

The rain had been falling on the village for three days." > "$d/t.txt" || echo "CAPÍTULO I

Llovía sobre el pueblo desde hacía tres días." > "$d/t.txt"
  out=$("$ROOT/app/.venv/bin/audiobook-mvp" build "$d/t.txt" --work-root "$d/work" --lang $lang) || return 1
  local w; w=$(echo "$out" | sed -n 's/^manifest=//p' | xargs dirname)
  export GPU_LOCK="$ROOT/gpu.lock"
  if [ "$1" = alltalk ] && [ "$TEST" != 1 ]; then sg docker -c "$ROOT/app/.venv/bin/audiobook-mvp speak '$w' --engine alltalk --format mp3"; else
    "$ROOT/app/.venv/bin/audiobook-mvp" speak "$w" --engine "$1" --format mp3; fi
}
if [ -z "${SIN_PRUEBA:-}" ]; then
  di "Probando cada motor con una frase (la primera vez bajan algunos modelos más)"
  declare -A MOTOR_DE=([kokoro]=kokoro [supertonic]=supertonic [qwen3]=qwen3-custom06 [voxcpm]=voxcpm2 [fish15]=fish15 [styletts2]=styletts2 [alltalk]=alltalk)
  for m in $MOTORES; do
    [[ " ${FALLOS[*]:-} " == *" $m "* ]] && continue
    paso "prueba-$m" probar "${MOTOR_DE[$m]}" >/dev/null 2>"$ROOT/prueba-$m.log" && echo "  OK   $m" || { echo "  FALLA $m (mira $ROOT/prueba-$m.log)"; FALLOS+=("prueba:$m"); }
  done
fi

pip_limpia() { "$ROOT/venvs/tools/bin/pip" cache purge >/dev/null 2>&1; rm -rf "$ROOT/pipcache" "$ROOT/prueba"; }
if [ ${#FALLOS[@]} -eq 0 ]; then
  pip_limpia
  di "LISTO. Para usarlo: INICIAR.bat (o dentro de Ubuntu: $ROOT/iniciar.sh) y abre http://localhost:8610"
else
  di "TERMINADO CON PROBLEMAS: ${FALLOS[*]}"
  echo "Vuelve a ejecutar INSTALAR.bat: retoma lo que falta. Si sigue fallando, manda el archivo $ROOT/instalacion.log"
  exit 1
fi
