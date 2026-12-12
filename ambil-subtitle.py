#!/usr/bin/env python3
"""ambil-subtitle — khusus mengambil subtitle/transkrip dari YouTube/file.

  python ambil-subtitle.py "<url>" [url/file lain ...] [--lang=id] [--style=roblox|pop]
  python ambil-subtitle.py ./video1.mp4 ./video2.mp4

Satu file atau banyak file sekaligus: semuanya diproses satu-satu
(folder hasil per video, anti bentrok). Pengiriman hasil mengikuti jumlah:
  - 1 file  -> SRT biasa di subtitle-hasil/<id>/ (+ link GoFile per file itu)
  - >1 file -> semua dibungkus 1 ZIP subtitle-hasil/subtitle-all.zip (+ 1 link GoFile)

Alur per file: unduh kualitas terbaik (yt-dlp, tanpa re-encode) -> transcribe
kata-demi-kata (faster-whisper) -> SRT rapi + caption gaya roblox/pop.
"""
import argparse, io, json, os, shutil, subprocess, sys, urllib.request, uuid, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable

def srt_ts(sec: float) -> str:
    total_ms = max(0, int(round(float(sec) * 1000)))
    h, rem = divmod(total_ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def write_grouped_srt(captions_path: Path, out_path: Path) -> None:
    data = json.loads(captions_path.read_text(encoding="utf8"))
    blocks = [f"{i}\n{srt_ts(l['start'])} --> {srt_ts(l['end'])}\n{l['text']}"
              for i, l in enumerate(data.get("lines", []), start=1) if l.get("text", "").strip()]
    out_path.write_text(("\n\n".join(blocks) + "\n") if blocks else "", encoding="utf8")

def load_env():
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf8", errors="ignore").splitlines():
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k, v = s.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

def upload_gofile(data: bytes, filename: str) -> str:
    """Upload satu file ke GoFile, kembalikan link downloadPage.
    Token opsional dari env GOFILE_TOKEN (tanpa token = guest)."""
    api = os.environ.get("GOFILE_API_BASE", "https://api.gofile.io").rstrip("/")
    headers = {}
    if os.environ.get("GOFILE_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GOFILE_TOKEN']}"
    with urllib.request.urlopen(urllib.request.Request(f"{api}/getServer", headers=headers), timeout=60) as r:
        server = json.loads(r.read().decode()).get("data", {}).get("server")
    if not server:
        raise RuntimeError("respons getServer GoFile tidak berisi server")
    server_url = server if "://" in server else (
        f"http://{server}" if ":" in server else f"https://{server}.gofile.io")
    boundary = "----kapaqqe" + uuid.uuid4().hex
    head = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
            f"filename=\"{filename}\"\r\nContent-Type: application/zip\r\n\r\n").encode()
    body = head + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"{server_url}/contents/uploadfile", data=body, method="POST",
                                 headers={**headers, "Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=600) as r:
        out = json.loads(r.read().decode())
    link = (out.get("data") or {}).get("downloadPage") or out.get("downloadPage")
    if not link:
        raise RuntimeError(f"link tidak ada di respons GoFile: {str(out)[:200]}")
    return link

def run(cmd):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    r = subprocess.run([str(c) for c in cmd], cwd=ROOT)
    if r.returncode != 0:
        raise RuntimeError(f"perintah gagal (exit {r.returncode}): {cmd[0]}")

def process_one(src: str, job_id, lang, model, style, out_dir: Path):
    """Satu file: unduh -> transcribe -> grouping -> kumpulkan. Return (job, dest) atau lempar exception."""
    dl = [PY, "pipeline/download.py", src]
    if job_id:
        dl.append(f"--id={job_id}")
    r = subprocess.run([str(c) for c in dl], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"unduhan gagal untuk {src}")
    info = json.loads(r.stdout.strip().splitlines()[-1])
    job, source = info["id"], Path(info["source"])
    print(f"sumber: {source} (id={job})")

    work_rel = f"work/{job}/orig"
    tr = [PY, "pipeline/transcribe.py", str(source.relative_to(ROOT)),
          f"--out={work_rel}", f"--model={model}"]
    if lang:
        tr.append(f"--lang={lang}")
    run(tr)

    cap_dir = ROOT / "public" / "captions"
    cap_dir.mkdir(parents=True, exist_ok=True)
    run(["node", "scripts/group-words.mjs", f"{work_rel}/words.json",
         f"public/captions/{job}.json", f"--style={style}"])

    dest = out_dir / job
    dest.mkdir(parents=True, exist_ok=True)
    work = ROOT / work_rel
    shutil.copy2(work / "transcript.srt", dest / "transcript.srt")
    write_grouped_srt(cap_dir / f"{job}.json", dest / f"{job}.srt")
    for name in ("segments.json", "words.json"):
        if (work / name).exists():
            shutil.copy2(work / name, dest / name)
    shutil.copy2(cap_dir / f"{job}.json", dest / f"{job}.captions.json")
    print(f"  selesai: {dest}")
    return job, dest

def zip_files(items, zip_path: Path):
    """items: list (arcname, path). Tulis satu ZIP, return daftar arcname."""
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for arc, p in items:
            if Path(p).exists():
                zf.write(p, arc)
    return zipfile.ZipFile(zip_path).namelist()

def main() -> int:
    ap = argparse.ArgumentParser(description="Ambil subtitle/transkrip SRT dari YouTube/file (multi-file didukung).")
    ap.add_argument("inputs", nargs="+", help="satu atau banyak URL YouTube / file video")
    ap.add_argument("--id", dest="job_id", help="nama job (hanya untuk tepat 1 input)")
    ap.add_argument("--lang", help="bahasa sumber: id, en, ... (kosong = auto-detect)")
    ap.add_argument("--model", default="large-v3", help="model Whisper (default large-v3)")
    ap.add_argument("--style", choices=["roblox", "pop"], default="roblox",
                    help="gaya pengelompokan caption SRT (default roblox)")
    ap.add_argument("--out-dir", default="subtitle-hasil", help="folder tujuan semua hasil")
    ap.add_argument("--no-upload", action="store_true",
                    help="jangan upload ke GoFile (default: subtitle dikirim via link GoFile)")
    a = ap.parse_args()
    if len(a.inputs) > 1 and a.job_id:
        ap.error("--id hanya boleh dipakai untuk tepat 1 input")

    out_dir = ROOT / a.out_dir
    ok, failed = [], []
    for i, src in enumerate(a.inputs, start=1):
        print(f"\n[{i}/{len(a.inputs)}] {src}")
        try:
            job, dest = process_one(src, a.job_id if len(a.inputs) == 1 else None,
                                    a.lang, a.model, a.style, out_dir)
            ok.append((job, dest))
        except Exception as e:
            failed.append((src, str(e)))
            print(f"  GAGAL: {e} (lanjut ke berikutnya)", file=sys.stderr)

    if not ok:
        print(f"\nSemua gagal ({len(failed)} input).", file=sys.stderr)
        return 1

    if not a.no_upload:
        load_env()
        try:
            if len(ok) == 1:
                job, dest = ok[0]
                buf_items = []
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                    for name in ("transcript.srt", f"{job}.srt", f"{job}.captions.json", "segments.json"):
                        if (dest / name).exists():
                            zf.write(dest / name, name)
                link = upload_gofile(buf.getvalue(), f"subtitle-{job}.zip")
                (dest / "gofile-link.txt").write_text(link + "\n", encoding="utf8")
                print(f"LINK GOFILE (subtitle): {link}")
            else:
                items = []
                for job, dest in ok:
                    for name in ("transcript.srt", f"{job}.srt", f"{job}.captions.json", "segments.json"):
                        if (dest / name).exists():
                            items.append((f"{job}/{name}", dest / name))
                combined = out_dir / "subtitle-all.zip"
                names = zip_files(items, combined)
                print(f"ZIP gabungan ({len(ok)} video): {names}")
                link = upload_gofile(combined.read_bytes(), "subtitle-all.zip")
                (out_dir / "gofile-link.txt").write_text(link + "\n", encoding="utf8")
                print(f"LINK GOFILE (semua subtitle): {link}")
        except Exception as e:
            print(f"PERINGATAN: upload GoFile gagal ({e}). File tetap ada di {out_dir}", file=sys.stderr)
    elif len(ok) > 1:
        items = []
        for job, dest in ok:
            for name in ("transcript.srt", f"{job}.srt", f"{job}.captions.json", "segments.json"):
                if (dest / name).exists():
                    items.append((f"{job}/{name}", dest / name))
        combined = out_dir / "subtitle-all.zip"
        print(f"ZIP gabungan dibuat lokal: {zip_files(items, combined)}")

    print(f"\nSELESAI: {len(ok)}/{len(a.inputs)} berhasil. Hasil di {out_dir}")
    for job, dest in ok:
        print(f"  {dest}")
    if failed:
        print("gagal:", [f[0] for f in failed])
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
