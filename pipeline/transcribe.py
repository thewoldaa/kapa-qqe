#!/usr/bin/env python3
"""Transkrip kata-per-kata (word timestamps) dengan faster-whisper.

  python pipeline/transcribe.py <media> --out=work/<id> [--lang=id|en] [--model=large-v3]

Output di folder --out:
  words.json      {language, segments:[{id,start,end,text,words:[{word,start,end}]}]}
  segments.json   ringkasan segmen (input tahap terjemahan)
  transcript.txt  teks polos per segmen
  transcript.srt  SRT rapi per segmen (format standar: nomor, timestamp
                  00:00:00,000 --> 00:00:00,000, teks) — siap pakai di player/editor
  audio16k.wav    audio mono 16 kHz hasil ekstraksi (sekali, lossless untuk ASR)

Fallback: jika faster-whisper tidak terpasang, memakai CLI whisperx bila ada.
"""
import argparse, json, os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def ffmpeg_exe() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        sys.exit("ffmpeg tidak ditemukan. Pasang ffmpeg (mis. winget install Gyan.FFmpeg) "
                 "atau: pip install imageio-ffmpeg")

def srt_ts(sec: float) -> str:
    """Detik -> timestamp SRT 'HH:MM:SS,mmm'."""
    total_ms = max(0, int(round(float(sec) * 1000)))
    h, rem = divmod(total_ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def write_srt(segments, path: Path) -> None:
    """SRT rapi: cue bernomor urut mengikuti segmen, satu teks per cue."""
    blocks = [f"{i}\n{srt_ts(s['start'])} --> {srt_ts(s['end'])}\n{s['text'].strip()}"
              for i, s in enumerate(segments, start=1) if s.get("text", "").strip()]
    path.write_text(("\n\n".join(blocks) + "\n") if blocks else "", encoding="utf8")

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("media")
    ap.add_argument("--out", required=True)
    ap.add_argument("--lang", default=None, help="id, en, ... (kosong = auto-detect)")
    ap.add_argument("--model", default="large-v3")
    a = ap.parse_args()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    wav = out / "audio16k.wav"
    subprocess.run([ffmpeg_exe(), "-y", "-v", "error", "-i", a.media,
                    "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)], check=True)

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return _whisperx_fallback(a, wav, out)

    # Muat audio via soundfile (bypass PyAV: versi lama di Colab tidak kenal
    # parameter baru faster-whisper). Device: env WHISPER_DEVICE bila diset,
    # selain itu coba CUDA dulu lalu fallback CPU (GPU Colab kadang gagal
    # "libcublas.so.12 not found" — restart tidak memperbaikinya).
    import soundfile as sf
    audio_data, _sr = sf.read(str(wav), dtype="float32")
    if getattr(audio_data, "ndim", 1) > 1:
        audio_data = audio_data.mean(axis=1)
    forced = os.environ.get("WHISPER_DEVICE")
    candidates = [(forced, os.environ.get("WHISPER_COMPUTE", "auto"))] if forced else \
        [("cuda", "float16"), ("cpu", "int8")]
    segments = None
    lang = None
    last_err = None
    for device, compute in candidates:
        try:
            model = WhisperModel(os.environ.get("WHISPER_MODEL", a.model),
                                 device=device, compute_type=compute)
            segs, info = model.transcribe(audio_data, language=a.lang, word_timestamps=True, vad_filter=True)
            raw = list(segs)  # error CUDA muncul saat encode (iterasi), bukan di panggilan
            lang = getattr(info, "language", None)
            segments = []
            for i, s in enumerate(raw):
                words = [{"word": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3)}
                         for w in (s.words or []) if w.word.strip()]
                segments.append({"id": i + 1, "start": round(s.start, 3), "end": round(s.end, 3),
                                 "text": s.text.strip(), "words": words})
            break
        except RuntimeError as e:
            last_err = e
            print(f"device {device} gagal ({e}); fallback berikutnya", file=sys.stderr)
    if segments is None:
        raise RuntimeError(f"Whisper gagal di semua device: {last_err}")
    (out / "words.json").write_text(json.dumps({"language": lang, "segments": segments}, indent=2), encoding="utf8")
    slim = [{k: s[k] for k in ("id", "start", "end", "text")} for s in segments]
    (out / "segments.json").write_text(json.dumps(slim, indent=2), encoding="utf8")
    (out / "transcript.txt").write_text("\n".join(s["text"] for s in segments), encoding="utf8")
    write_srt(segments, out / "transcript.srt")
    print(json.dumps({"segments": len(segments), "language": lang, "words": str(out / "words.json"),
                      "srt": str(out / "transcript.srt")}))
    return 0

def _whisperx_fallback(a, wav: Path, out: Path) -> int:
    if shutil.which("whisperx") is None:
        print("faster-whisper tidak terpasang dan whisperx tidak ada.\n"
              "Pasang: pip install -r requirements.txt", file=sys.stderr)
        return 1
    cmd = ["whisperx", str(wav), "--model", a.model, "--output_format", "json",
           "--output_dir", str(out)]
    if a.lang:
        cmd += ["--language", a.lang]
    subprocess.run(cmd, check=True)
    raw = json.loads((out / (wav.stem + ".json")).read_text(encoding="utf8"))
    segments = []
    for i, s in enumerate(raw.get("segments", [])):
        segments.append({"id": i + 1, "start": s["start"], "end": s["end"], "text": s["text"].strip(),
                         "words": [{"word": w["word"].strip(), "start": w["start"], "end": w["end"]}
                                    for w in s.get("words", [])]})
    payload = {"language": raw.get("language"), "segments": segments}
    (out / "words.json").write_text(json.dumps(payload, indent=2), encoding="utf8")
    slim = [{k: s[k] for k in ("id", "start", "end", "text")} for s in segments]
    (out / "segments.json").write_text(json.dumps(slim, indent=2), encoding="utf8")
    (out / "transcript.txt").write_text("\n".join(s["text"] for s in segments), encoding="utf8")
    write_srt(segments, out / "transcript.srt")
    print(json.dumps({"segments": len(segments), "language": payload["language"],
                      "srt": str(out / "transcript.srt")}))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
