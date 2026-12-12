#!/usr/bin/env python3
"""Unduh video kualitas terbaik dengan yt-dlp (pengganti scraping ytdown.to).

yt-dlp mengambil stream sumber terbaik langsung dari YouTube dan menggabungkan
video+audio TANPA re-encode (hanya mux), jadi kualitas tidak turun. Situs
downloader pihak ketiga tidak dipakai: hasilnya sering dibatasi 720p, lambat,
dan format/title-nya berubah-ubah.

  python pipeline/download.py "<youtube-url>" [--id=nama-job] [--max-height=1080]
  python pipeline/download.py ./video-lokal.mp4 --id=jobku   (file lokal disalin)

Output: inbox/<id>/source.<ext> (read-only dari sini) + work/<id>/download.json
Baris terakhir stdout adalah JSON: {"id": ..., "source": "...", "title": ...}
"""
import argparse, json, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def slug(s: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_-]+", "-", s or "").strip("-").lower()
    return s[:60] or "video"

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("url_or_file")
    ap.add_argument("--id", dest="job_id")
    ap.add_argument("--max-height", type=int)
    a = ap.parse_args()

    src = Path(a.url_or_file)
    if src.is_file():  # file lokal: salin utuh, jangan diubah setelah ini
        job = slug(a.job_id or src.stem)
        dest_dir = ROOT / "inbox" / job
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"source{src.suffix.lower()}"
        if dest.resolve() != src.resolve():
            shutil.copy2(src, dest)
        print(json.dumps({"id": job, "source": str(dest), "title": src.stem}))
        return 0

    if shutil.which("yt-dlp") is None and not _module_ok():
        print("yt-dlp tidak ditemukan. Pasang: pip install -r requirements.txt", file=sys.stderr)
        return 1

    height = f"[height<={a.max_height}]" if a.max_height else ""
    fmt = f"bv*{height}+ba/best{height}/best"
    job = a.job_id
    # yt-dlp menentukan nama akhir sendiri; kita timpa namanya ke source.<ext>
    probe_cmd = ["yt-dlp", "--no-playlist", "-J", "--skip-download", a.url_or_file]
    info = json.loads(subprocess.run(probe_cmd, capture_output=True, text=True, check=True).stdout)
    video_id = slug(info.get("display_id") or info.get("id") or "video")
    job = slug(job or video_id)
    dest_dir = ROOT / "inbox" / job
    dest_dir.mkdir(parents=True, exist_ok=True)
    tmp_tmpl = str(dest_dir / "download.%(ext)s")
    cmd = ["yt-dlp", "--no-playlist", "--no-progress", "-f", fmt,
           "--merge-output-format", "mp4", "-o", tmp_tmpl, a.url_or_file]
    # merge ke mp4 hanya mux bila codec kompatibel; bila tidak, yt-dlp memberi
    # mkv (tetap tanpa re-encode). Tahap remux di run.py menanganinya.
    r = subprocess.run(cmd)
    if r.returncode != 0:
        # coba tanpa memaksa mp4
        cmd2 = ["yt-dlp", "--no-playlist", "--no-progress", "-f", fmt, "-o", tmp_tmpl, a.url_or_file]
        if subprocess.run(cmd2).returncode != 0:
            return 1
    files = [p for p in dest_dir.glob("download.*") if p.suffix.lower() in {".mp4", ".mkv", ".webm", ".mov"}]
    if not files:
        print("unduhan gagal: file hasil tidak ditemukan", file=sys.stderr)
        return 1
    dest = dest_dir / f"source{files[0].suffix.lower()}"
    files[0].replace(dest)
    work = ROOT / "work" / job
    work.mkdir(parents=True, exist_ok=True)
    (work / "download.json").write_text(json.dumps(
        {"id": job, "url": a.url_or_file, "title": info.get("title"),
         "duration": info.get("duration"), "source": str(dest)}, indent=2), encoding="utf8")
    # Thumbnail terbaik dari metadata YouTube (disimpan untuk folder hasil).
    thumbs = info.get("thumbnails") or []
    if thumbs:
        try:
            import urllib.request
            best = max(thumbs, key=lambda t: (t.get("width") or 0) * (t.get("height") or 0))
            url = best.get("url")
            if url:
                ext = Path(url.split("?")[0]).suffix.lower()
                if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
                    ext = ".jpg"
                urllib.request.urlretrieve(url, work / f"thumbnail{ext}")
        except Exception as e:  # thumbnail opsional — jangan gagalkan unduhan
            print(f"thumbnail gagal diunduh (lanjut): {e}", file=sys.stderr)
    print(json.dumps({"id": job, "source": str(dest), "title": info.get("title")}))
    return 0

def _module_ok() -> bool:
    try:
        import yt_dlp  # noqa
        return True
    except Exception:
        return False

if __name__ == "__main__":
    raise SystemExit(main())
