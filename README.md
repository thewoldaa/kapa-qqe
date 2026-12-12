# kapa-qqe — khusus ambil subtitle

Paket ramping satu tujuan: dari link YouTube (atau file) menjadi **subtitle
SRT yang rapi**. Tidak ada Remotion, dubbing, atau VPS di paket ini.

## Pasang (sekali)

Prasyarat: Python 3.11+ dan ffmpeg di PATH.

```powershell
winget install Gyan.FFmpeg
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Pakai

```powershell
.\.venv\Scripts\python.exe ambil-subtitle.py "<url-youtube>" --style=roblox
.\.venv\Scripts\python.exe ambil-subtitle.py "<url-youtube>" --style=pop --lang=id
.\.venv\Scripts\python.exe ambil-subtitle.py .\video.mp4 --id=kerjaanku

# Multi-file: banyak URL/file sekaligus, diproses satu-satu ke foldernya sendiri.
# 1 file -> hasil biasa; lebih dari 1 file -> 1 ZIP gabungan + 1 link GoFile.
.\.venv\Scripts\python.exe ambil-subtitle.py "<url-pertama>" "<url-kedua>" .\video-lain.mp4 --style=roblox
```

## Hasil (satu folder)

Semua masuk ke `subtitle-hasil\<id>\`:

| File | Isi |
| --- | --- |
| `transcript.srt` | SRT transkrip asli per segmen (standar, bernomor) |
| `<id>.srt` | SRT caption terkelompok gaya saat ini (roblox/pop) |
| `<id>.captions.json` | caption JSON + word timestamps per baris |
| `segments.json`, `words.json` | data segmen & kata per kata |

Alur di dalamnya: unduh kualitas terbaik via yt-dlp (tanpa re-encode) →
transcribe kata-per-kata faster-whisper → SRT. Bahasa sumber auto-detect
kecuali diisi lewat `--lang`.

Setelah terkumpul, subtitle **dikirim via link GoFile** dan link-nya dicetak di
akhir output: 1 file = ZIP berisi SRT file itu; lebih dari 1 file = satu
ZIP gabungan (`subtitle-all.zip`, folder per video) dengan satu link.
Token GoFile opsional lewat `GOFILE_TOKEN` di `.env`
(tanpa token = guest). Matikan pengiriman dengan `--no-upload`.

## Versi Google Colab (tanpa GoFile — unduh langsung)

Ada **tiga** notebook Colab di folder `colab/`:

| Notebook | Isi |
| --- | --- |
| `colab-subtitle-dub.ipynb` | full: transcript + terjemahan Indonesia + dubbing lokal + video jadi |
| `colab-transcript-srt.ipynb` | transcript saja: ambil transcript + rapikan SRT (tanpa dubbing/video) |
| `colab-multi-edit-zip.ipynb` | multi-file + transcript + editing ganti subtitle layar (blur + subtitle baru gaya subtitle-studio) → 1 ZIP |

Keduanya: isi `VIDEO_URL` (atau upload file), Run All, lalu hasil **diunduh
langsung** dari Colab (`files.download`) — tanpa upload GoFile, karena
Colab memang menyediakan unduhan langsung. Tanpa API key di mana pun.
Detail: `colab/README-COLAB.md`.
