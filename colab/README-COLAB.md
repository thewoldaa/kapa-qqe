# Colab: subtitle + dubbing Indonesia otomatis, tanpa API key

Ada **dua** notebook di folder ini:

| Notebook | Isi |
| --- | --- |
| `colab-subtitle-dub.ipynb` | full: transcript + terjemahan Indonesia + dubbing lokal + video jadi |
| `colab-transcript-srt.ipynb` | transcript saja: ambil transcript dari video/YouTube + rapikan SRT, tanpa dubbing/video |
| `colab-multi-edit-zip.ipynb` | multi-file + transcript + terjemahan + editing ganti subtitle layar (blur band + subtitle baru) → semua hasil 1 ZIP |

Yang di bawah ini menjelaskan notebook full; notebook transcript-only
alur dan cara pakainya sama (isi `VIDEO_URL` → Run All → SRT terunduh
langsung), hanya berhenti sampai `transcript.srt` + `subtitle-<gaya>.srt`.

Notebook transcript juga punya **mode multi-file** (`MULTI_FILE=True` di
sel parameter): upload banyak video sekaligus, semuanya ditranskrip
**satu-satu berurutan**, masing-masing ke foldernya sendiri
(`/content/<JOB_ID>/<slug-video>/`) supaya tidak saling menimpa.
Caranya ada dua: (a) di dialog upload tahan **Ctrl+klik** untuk memilih
banyak file sekaligus, atau (b) upload lewat panel Files Colab lalu
biarkan `SCAN_CONTENT=True` memindai semua video di `/content`.
Kalau yang diterima hanya 1 file, notebook mencetak peringatan. Pengiriman
hasilnya mengikuti jumlah file: **1 file dikirim biasa** (SRT langsung
terunduh), **lebih dari 1 file dibungkus jadi satu ZIP**
(`<JOB_ID>-subtitle-all.zip`, folder per video di dalamnya) dan terunduh
sekali jalan.

## Pakai

1. Buka [colab.research.google.com](https://colab.research.google.com) → File → Upload → pilih `colab-subtitle-dub.ipynb` (atau salin ke Google Drive lalu buka).
2. (Disarankan) Runtime → Change runtime type → GPU (T4) agar Whisper cepat.
3. Isi `VIDEO_URL` di sel pertama dengan link YouTube, **atau** biarkan kosong untuk upload file.
4. **Runtime → Run all** — satu kali jalan sampai selesai.
5. Hasil terunduh otomatis: video dubbing + file-file SRT. Opsional simpan ke Drive dengan `SAVE_TO_DRIVE = True`.

## Yang dikerjakan otomatis

| Tahap | Cara lokal di Colab | API key? |
| --- | --- | --- |
| Unduh video terbaik | yt-dlp (mux, tanpa re-encode) | tidak |
| Transkrip + word timestamps | faster-whisper (GPU bila ada) | tidak |
| Terjemahan ke Indonesia | deep-translator (Google Translate web) | tidak |
| Perapian caption | grouping gaya roblox (maks 4 kata/22 char) | tidak |
| Dubbing Indonesia | Piper TTS voice `id_ID-news_tts-medium` (lokal) | tidak |
| Pasang ke timeline | klip per segmen di start aslinya, maks percepat 1.10x, loudnorm | tidak |
| Gabung video | video **copy** (tanpa re-encode) + audio dubbing AAC + track subtitle ID | tidak |

Output di folder kerja Colab (`/content/colab-dub/`): `video-dub-id.mp4`,
`transcript-original.srt`, `subtitle-id.srt`, `subtitle-id-roblox.srt`,
`dubbing-id.wav`, `words.json`.

## Batasan jujur

- Runtime gratis Colab punya limit sesi/GPU tidak selalu tersedia; untuk CPU Whisper pakai model `medium` agar lebih cepat selesai.
- Suara dubbing adalah **satu voice Piper Indonesia yang konsisten**, bukan clone suara asli. Mode clone (F5-TTS) bisa ditambahkan, tetapi instalasi & modelnya berat dan kualitasnya berubah-ubah — sengaja tidak dijadikan default.
- Terjemahan Google web tanpa key bisa kena rate-limit pada video panjang; notebook mencoba ulang 3× per segmen.
- Kualitas SRT akhir sangat bergantung pada kualitas transkrip Whisper (mis. nama diri/istilah asing bisa perlu koreksi manual).
