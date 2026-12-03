"""Separación de instrumentos con IA (Demucs htdemucs_6s). Opcional: requiere PyTorch."""

from __future__ import annotations

import functools

import numpy as np

MODEL = "htdemucs_6s"  # stems: drums, bass, other, vocals, guitar, piano


@functools.lru_cache(maxsize=1)
def available() -> bool:
    try:
        import demucs  # noqa: F401
        import torch  # noqa: F401
        return True
    except Exception:
        return False


@functools.lru_cache(maxsize=1)
def device_name() -> str:
    import torch

    if torch.cuda.is_available():
        return f"GPU ({torch.cuda.get_device_name(0)})"
    return "CPU"


def separate(audio: np.ndarray, sr: int, progress=None) -> dict[str, np.ndarray]:
    """audio: (2, n) float32 a 44100 Hz. Devuelve {stem: (2, n)}."""
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model

    model = get_model(MODEL)
    model.eval()
    if sr != model.samplerate:
        raise ValueError(f"Demucs necesita {model.samplerate} Hz")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cpu":
        torch.set_num_threads(max(1, torch.get_num_threads()))
    wav = torch.from_numpy(np.ascontiguousarray(audio, dtype=np.float32))
    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-8
    wav = (wav - mean) / std
    total = wav.shape[-1]
    n_models = len(getattr(model, "models", [model]))

    def cb(d: dict):
        if progress and d.get("state") == "end":
            idx = d.get("model_idx_in_bag", 0)
            frac = (d.get("segment_offset", 0) + 1) / max(1, d.get("audio_length", total))
            progress(min(1.0, (idx + frac) / n_models))

    def run(dev: str):
        with torch.no_grad():
            try:
                return apply_model(model, wav[None], device=dev, split=True, overlap=0.25,
                                   shifts=1, progress=False, callback=cb)[0]
            except TypeError:  # versiones de demucs sin callback
                return apply_model(model, wav[None], device=dev, split=True, overlap=0.25, shifts=1)[0]

    try:
        out = run(device)
    except RuntimeError as e:
        # GPU sin memoria suficiente o no soportada por esta versión de PyTorch: usar la CPU.
        if device != "cuda":
            raise
        torch.cuda.empty_cache()
        model.cpu()
        out = run("cpu")
    out = out * std + mean
    return {name: out[i].cpu().numpy() for i, name in enumerate(model.sources)}
