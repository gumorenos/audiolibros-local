"""Trabajador de síntesis: corre dentro del entorno Python de cada motor.

Uso: python engine_worker.py jobs.json spec.json
jobs: [{id, text, lang, out}]   spec: {engine, ...opciones del motor (ver config/default.yaml)}
Escribe cada WAV como out.part y lo renombra al terminar, así un corte nunca deja un WAV a medias.
No importa nada de audiobook_mvp (el entorno del motor no lo tiene).
"""
import json, os, sys, time

LANG_NAME = {"es": "Spanish", "en": "English"}


def write_wav(out, wav, sr):
    import numpy as np, soundfile as sf
    wav = np.asarray(wav, dtype="float32").squeeze()
    sf.write(out + ".part", wav, sr, format="WAV", subtype="PCM_16")
    os.replace(out + ".part", out)


def start_alltalk(spec, base):
    """Si AllTalk no responde, arranca su contenedor a mano; devuelve la función que lo para (si lo arrancamos nosotros)."""
    import glob, shutil, subprocess, tempfile, urllib.request

    def ready():
        try:
            return b"Ready" in urllib.request.urlopen(base + "/api/ready", timeout=3).read()
        except Exception:
            return False

    if ready():
        return lambda: None
    app, port = spec["app_dir"], base.rsplit(":", 1)[1]
    name = "audiobook-alltalk"
    libs = tempfile.mkdtemp(prefix="nvlibs_")
    out = tempfile.mkdtemp(prefix="alltalk_out_")
    if spec.get("docker_gpus"):                                      # Docker con nvidia-container-toolkit (WSL2 en Windows)
        gpu = ["--gpus", "all"]
    else:                                                            # sin toolkit (Linux nativo): dispositivos del driver y sus librerías copiadas
        ver = subprocess.run(["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"], capture_output=True, text=True).stdout.strip()
        for n in ("libcuda", "libnvidia-ml", "libnvidia-ptxjitcompiler", "libnvidia-nvvm", "libnvidia-cfg"):
            for f in glob.glob(f"/usr/lib/x86_64-linux-gnu/{n}.so.{ver}"):
                shutil.copy(f, libs)
                os.symlink(os.path.basename(f), f"{libs}/{n}.so.1")
        gpu = ["--device", "/dev/nvidiactl", "--device", "/dev/nvidia0", "--device", "/dev/nvidia-uvm", "--device", "/dev/nvidia-uvm-tools",
               "-v", f"{libs}:/usr/local/nvidia/lib64:ro", "-e", "LD_LIBRARY_PATH=/usr/local/nvidia/lib64", "-e", "NVIDIA_VISIBLE_DEVICES=all"]
    subprocess.run(["docker", "rm", "-f", name], capture_output=True)
    r = subprocess.run(["docker", "run", "-d", "--name", name, *gpu, "-p", f"127.0.0.1:{port}:7851",
                        "-v", f"{app}/dockerconfig.json:/app/confignew.json:ro", "-v", f"{app}/models:/app/models:ro",
                        "-v", f"{app}/voices:/app/voices:ro", "-v", f"{out}:/app/outputs", spec["image"]], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("docker run falló: " + r.stderr.strip()[-200:])

    def stop():
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        shutil.rmtree(libs, ignore_errors=True); shutil.rmtree(out, ignore_errors=True)

    for _ in range(80):                                              # hasta ~4 min (compila DeepSpeed la primera vez)
        if ready():
            return stop
        time.sleep(3)
    stop()
    raise RuntimeError("AllTalk no arrancó")


def load(spec):
    """Devuelve synth(text, lang) -> (wav, sample_rate) y una función close()."""
    eng = spec["engine"]
    if eng == "kokoro":
        from kokoro import KPipeline
        pipes = {}
        def synth(text, lang):
            code = {"es": "e", "en": "a"}[lang]
            p = pipes.setdefault(code, KPipeline(lang_code=code, repo_id="hexgrad/Kokoro-82M"))
            import numpy as np
            return np.concatenate([np.asarray(x[2]) for x in p(text, voice=spec["voices"][lang], speed=spec.get("speed", 1.0))]), 24000
        return synth, lambda: None
    if eng == "supertonic":
        from supertonic import TTS
        tts = TTS(model_dir=spec["model_dir"], auto_download=False)
        styles = {}
        def synth(text, lang):
            v = spec["voices"][lang]
            st = styles.setdefault(v, tts.get_voice_style(voice_name=v))
            wav, _ = tts.synthesize(text, voice_style=st, lang=lang)
            return wav, tts.sample_rate
        return synth, lambda: None
    if eng.startswith("qwen3"):
        import torch
        from qwen_tts import Qwen3TTSModel
        m = Qwen3TTSModel.from_pretrained(spec["model"], device_map="cuda:0", dtype=torch.bfloat16)
        def synth(text, lang):
            if spec["mode"] == "custom":
                w, sr = m.generate_custom_voice(text=text, language=LANG_NAME[lang], speaker=spec["voices"][lang])
            else:
                w, sr = m.generate_voice_design(text=text, language=LANG_NAME[lang], instruct=spec["instruct"][lang])
            return w[0], sr
        return synth, lambda: None
    if eng == "voxcpm2":
        from voxcpm import VoxCPM
        m = VoxCPM.from_pretrained(spec["model"], load_denoiser=False, optimize=False)
        sr = m.tts_model.sample_rate
        return (lambda text, lang: (m.generate(text=text, cfg_value=2.0, inference_timesteps=10), sr)), lambda: None
    if eng == "fish15":
        import subprocess, urllib.request
        ck, port = spec["checkpoint"], "8091"
        proc = subprocess.Popen([sys.executable, "tools/api_server.py", "--listen", "127.0.0.1:" + port, "--half",
                                 "--llama-checkpoint-path", ck,
                                 "--decoder-checkpoint-path", ck + "/firefly-gan-vq-fsq-8x1024-21hz-generator.pth",
                                 "--decoder-config-name", "firefly_gan_vq"],
                                cwd=spec["app_dir"], env=dict(os.environ, PYTHONPATH=spec["app_dir"]),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(120):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/health", timeout=3); break
            except Exception:
                if proc.poll() is not None:
                    raise RuntimeError("fish: el servidor no arrancó")
                time.sleep(3)
        import io, soundfile as sf
        def synth(text, lang):
            req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/tts", headers={"Content-Type": "application/json"},
                                         data=json.dumps({"text": text, "format": "wav", "seed": spec.get("seed", 7)}).encode())
            w, sr = sf.read(io.BytesIO(urllib.request.urlopen(req, timeout=600).read()))
            return w, sr
        return synth, proc.terminate
    if eng == "styletts2":
        import torch
        _load = torch.load
        torch.load = lambda *a, **k: _load(*a, **{**k, "weights_only": False})   # checkpoint oficial de StyleTTS2; torch >= 2.6 lo rechaza por defecto
        from styletts2 import tts
        m = tts.StyleTTS2()
        return (lambda text, lang: (m.inference(text, diffusion_steps=5, embedding_scale=1), 24000)), lambda: None
    if eng == "alltalk":
        import io, urllib.parse, urllib.request, soundfile as sf
        base = spec["base_url"].rstrip("/")
        stop_container = start_alltalk(spec, base)
        def synth(text, lang):
            d = urllib.parse.urlencode({"text_input": text, "text_filtering": "standard", "character_voice_gen": spec["voices"][lang],
                                        "narrator_enabled": "false", "narrator_voice_gen": spec["voices"][lang], "text_not_inside": "character",
                                        "language": lang, "output_file_name": "audiobook_tmp", "output_file_timestamp": "true",
                                        "autoplay": "false", "autoplay_volume": "0.8"}).encode()
            r = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/api/tts-generate", data=d), timeout=600).read())
            w, sr = sf.read(io.BytesIO(urllib.request.urlopen(base + "/audio/" + r["output_file_path"].split("/")[-1], timeout=120).read()))
            return w, sr
        return synth, stop_container
    raise SystemExit(f"motor desconocido: {eng}")


def main():
    jobs = json.load(open(sys.argv[1])); spec = json.load(open(sys.argv[2]))
    synth, close = load(spec)
    try:
        for j in jobs:
            if os.path.exists(j["out"]):
                continue
            for attempt in (1, 2):
                try:
                    t0 = time.time()
                    wav, sr = synth(j["text"], j["lang"])
                    write_wav(j["out"], wav, sr)
                    print(f"OK {j['id']} {time.time() - t0:.1f}s", flush=True)
                    break
                except Exception as e:                     # el runner reintenta lo que falte
                    print(f"FAIL {j['id']} intento {attempt}: {e!r:.200}", flush=True)
    finally:
        close()


if __name__ == "__main__":
    main()
