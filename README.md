<p align="center">
  <img src="mainphoto.jpeg" alt="Telegram Downloader Logo" width="600" height="600" style="border-radius: 50%;" />
</p>

# Telegram Downloader (fork) — v1.0.2

A fork of [jsavargas/telegram-downloader](https://github.com/jsavargas/telegram-downloader), the Telegram bot that downloads the files you send it (and links, through yt-dlp) into a Docker volume.

This fork adds **disk-space awareness** and a **built-in organizer** that moves finished downloads into a Plex/Jellyfin-style library, so you no longer need a second container for that.

> Based on upstream `1.0.0-r22`. For the base configuration (API credentials, authorized users, yt-dlp options, etc.) see the upstream README. This fork is not affiliated with the upstream author.

---

## What's new in 1.0.2

### Disk space

- **Free space in every message.** The "Download completed" message now ends with a `Free Space` line, measured on the `/download` volume.
- **Low-disk warning.** If the free space is below a threshold, the message also carries a `⚠️ LOW DISK SPACE` line. The threshold is configurable with `LOW_DISK_GB` (default `5`).
- **Not enough space? The download is skipped.** Before downloading a file sent through Telegram, the bot checks that it fits plus a safety reserve (`DISK_RESERVE_GB`, default `1`). If it doesn't, the message says `NOT DOWNLOADED: not enough disk space` and nothing is downloaded.
- **`/espacio` command.** Replies instantly with free, used and total space. Only authorized users get an answer.

### Built-in organizer

When a download finishes, the bot moves the file to its place in your library and reports it in the same message (`Organizer:` line).

| File | Destination |
|---|---|
| Books (`.epub .pdf .mobi .azw3 .cbz .cbr`) | `Books/` |
| Video recognised as an episode (`.mkv .mp4 .avi .mov .m4v`) | `Series/<Title> S<season>/` (e.g. `Series/Mindhunter S01/`) |
| Any other video | `Peliculas/` |
| Anything else (photos, `.torrent`, `.md`...) | **not moved** → `NOT MOVED: ...` |

- Episodes are detected with [guessit](https://github.com/guessit-io/guessit).
- Series folders are matched ignoring case, accents and punctuation, so `csi 1x01` goes into an existing `CSI S01`.
- A new season of a series you already have (`CSI 2x01` when `CSI S01` exists) creates `CSI S02` automatically.
- The organizer never overwrites: if the destination file already exists, the file stays where it is with `NOT MOVED: ya existe en destino`.
- Every case that is not moved starts with `NOT MOVED` and says why (unknown file type, series title/season not detected, already exists, move error).

> The folder names `Books`, `Peliculas` and `Series` are fixed in the code.

### Asks you when it can't be sure of the series

A file called `Malas intenciones 1x01.mkv` is ambiguous: is that the series, or the title of the episode? When the detected title doesn't match any folder in `Series`, the bot does **not** create a new folder. It leaves the file in `completed` and attaches buttons to the message:

- **📂 Choose existing series** — lists the folders of that season (e.g. all the `... S01`) so you can pick the right one.
- **✅ Create with this title** — creates the folder with the detected title.
- **✏️ Other title** — the bot asks you to reply to its message with the series title.
- **🚫 Leave unmoved** — keeps the file in `completed`.

Pending questions are stored in `/config/pending_series.json`, so they survive restarts. Tip: create your series folders in advance; anything that matches them is moved without asking.

### Docker image and CI

- Image based on `python:3.12-slim`: about **640 MB instead of 1.6 GB** with the full Python image.
- `pyrogram` is pinned to `2.0.106`.
- A GitHub Actions workflow (`.github/workflows/docker-ghcr.yml`) builds and publishes the image to **GitHub Container Registry**, with no secrets to configure. It runs on pushes that touch the code, manually, and **every Monday at 04:00 UTC**, so the image always ships a recent `yt-dlp`.
- The original Docker Hub workflow is kept in the repo but disabled in this fork.

---

## Quick start

```yaml
services:
  telegram-downloader:
    image: ghcr.io/saezmd/telegram-downloader:latest
    container_name: telegram-downloader
    restart: unless-stopped
    environment:
      - API_ID=your_api_id
      - API_HASH=your_api_hash
      - BOT_TOKEN=your_bot_token
      - AUTHORIZED_USER_ID=your_telegram_user_id
      - TZ=Europe/Madrid
      - PUID=1001
      - PGID=1001
      # New in this fork
      - LOW_DISK_GB=5
      - DISK_RESERVE_GB=1
      - LIBRARY_DIR=/watch
      - ORGANIZER_DRY_RUN=true   # switch to false when the messages look right
    volumes:
      - ./config:/config
      - /path/to/library/telegrambot2:/download
      - /path/to/library:/watch
    tty: true
```

`/path/to/library` is the folder that contains `Books`, `Peliculas` and `Series`.

**Why two mounts of the same disk?** The organizer reads the finished file through `/watch` (`/download` is mapped to `/watch/telegrambot2`), so the move is an instant rename. Moving between two different mount points would copy the whole file first and need as much free space as the file itself. If your layout differs, adjust `ORGANIZER_SRC_FROM` and `ORGANIZER_SRC_TO`.

**Start with `ORGANIZER_DRY_RUN=true`.** The bot then only reports where each file *would* go (`DRY RUN: ...`) and moves nothing. Once the messages look right, set it to `false` and update the stack.

### Environment variables added by this fork

| Variable | Default | Description |
|---|---|---|
| `LOW_DISK_GB` | `5` | Free-space threshold (GB) below which the warning is shown. Use a plain number (`2.5`, not `2.5GB`). |
| `DISK_RESERVE_GB` | `1` | GB that must remain free after a download. If the file doesn't fit with this reserve, it is skipped. |
| `LIBRARY_DIR` | `/mnt/plexmedia` | Library root with `Books`, `Peliculas` and `Series`, as seen inside the container (use `/watch` in the example above). |
| `ORGANIZER_DRY_RUN` | `false` | `true` = report only, don't move anything. |
| `ORGANIZER_SRC_FROM` | `/download` | Path prefix of the downloads as the bot knows it. |
| `ORGANIZER_SRC_TO` | `/watch/telegrambot2` | Same folder as seen through the library mount. |
| `ORGANIZER_PENDING_FILE` | `/config/pending_series.json` | Where unanswered series questions are saved. |

---

## What the messages look like

```
Download completed

File Name: Mindhunter 1x01.mkv
Download Folder: /download/completed
File Size: 1.70 MB
...
Free Space: 62.10 GB
Organizer: 📺 Serie → /watch/Series/Mindhunter S01 (carpeta ya existía)
```

```
Organizer: NOT MOVED: tipo de archivo no reconocido (.jpg)
Organizer: NOT MOVED: ¿serie nueva? «Malas intenciones» T1, pendiente de confirmar
```

---

## Known limitations

- **The image is built for `linux/arm64` only** (it was made for an Oracle Ampere server). To use it on `amd64`, build it yourself or change `platforms` (and the runner) in the workflow.
- The free-space pre-check and the series-title buttons only apply to **files sent through Telegram**. The organizer also runs when the summary is created for URL downloads (yt-dlp), but an unrecognised series from a URL is just left in `completed` as `NOT MOVED`, without buttons.
- Several downloads can run at once (`MAX_CONCURRENT_TASKS`), and each one checks the free space on its own, so together they can exceed what's left.
- A title typed with **✏️ Other title** is used as typed: a typo creates a wrong folder. Prefer the list of existing series.
- The organizer and its messages are partly in Spanish (`Peliculas`, `carpeta NUEVA`...).

---

## Credits

Built on [jsavargas/telegram-downloader](https://github.com/jsavargas/telegram-downloader). Check the upstream repository for its license and base documentation.
