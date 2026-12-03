"""Prueba de extremo a extremo con audio sintético: genera, mide sincronía."""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chartmaker.pipeline import Options, generate
from tests.synth import make
from tests.eval_sync import evaluate

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
precise = "--precise" in sys.argv
for bpm in (96.0, 128.0, 165.0):
    wav = out / f"synth_{int(bpm)}.wav"
    make(wav, bpm=bpm)
    t = time.time()
    r = generate(Options(source=str(wav), title=f"Synth {int(bpm)}", artist="Test", out_dir=str(out / "songs"), precise=precise),
                 progress=lambda f, m: None)
    ev = evaluate(r.folder / "notes.chart", wav.with_suffix(".json"), pad=r.pad)
    print(f"BPM real {bpm} -> detectado {r.bpm:.2f} | {time.time()-t:.1f}s | notas {r.notes_per_diff} | {ev}")
