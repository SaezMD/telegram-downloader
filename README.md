<p align="center">
  <img src="mainphoto.jpeg" alt="Telegram Downloader Logo" width="600" height="600" style="border-radius: 50%;" />
</p>

# Telegram Downloader (SaezMD fork)

Telegram bot that downloads the media you send or forward to it, stores it on your server, and organizes it into a media library (Books, Movies, TV series) that Plex or Jellyfin can read.

This is a fork of [jsavargas/telegram-downloader](https://github.com/jsavargas/telegram-downloader), extended with disk space management, automatic organization, and library maintenance commands.

**Current version: 1.0.3**

---

## Features

- Download documents, videos, audio, photos and animations sent or forwarded to the bot.
- Free disk space shown in every "Download completed" message.
- Warning when free space drops below a configurable threshold.
- Refuses downloads that would not fit on the disk, keeping a configurable reserve.
- Automatic organization of finished downloads into `Books/`, `Peliculas/` and `Series/`.
- Interactive questions when the bot does not know which series folder a file belongs to.
- One question per album: files forwarded together that belong to the same series share a single question, and your answer applies to all of them.
- Persistent pending questions: they survive container restarts.
- Commands to check disk space, create series folders, and delete content with confirmation.

---

## Commands

| Command | Who | Description |
|---|---|---|
| `/help` | Authorized users | Shows the list of commands. |
| `/version` | Authorized users | Shows the bot version. |
| `/espacio` | Authorized users | Shows free, used and total space of the download disk. |
| `/nueva <name>` | Authorized users | Creates a series folder in `Series/` with the exact name you give. Example: `/nueva El loto blanco` |
| `/borrar` | Authorized users | Deletes a series folder or a movie/file after confirmation. See below. |

Other commands inherited from the original project (rename, move, extension and group rules) are still available. Run `/help` for the full list.

### `/borrar`

1. Send `/borrar`.
2. Choose **Serie** or **Película**.
   - **Serie** lists the folders inside `Series/`.
   - **Película** lists the files in `Peliculas/` and `downloads/`, with the folder shown next to each name.
3. Pick an item. The bot shows its name, total size and number of files.
4. Confirm with **Sí, borrar**, or cancel.

Deletion is permanent: there is no trash folder. The bot only deletes items directly inside those folders, does not follow symbolic links, and refuses to delete while a download is in progress.

---

## How organization works

When a download finishes, the bot decides where the file goes based on its name:

| File | Destination |
|---|---|
| Books (`.epub .pdf .mobi .azw3 .cbz .cbr`) | `Books/` |
| Video recognized as an episode | `Series/<Title> S<season>/` |
| Other video (`.mkv .mp4 .avi .mov .m4v`) | `Peliculas/` |
| Anything else | Not moved. The message says `NOT MOVED: tipo de archivo no reconocido`. |

Rules:

- Files are never overwritten. If the destination exists, the file is left in place.
- Series folder names are compared without accents, case or punctuation.
- If the series title is **not** already in `Series/`, the bot does not create the folder by itself. It asks you with buttons:
  - **Elegir serie existente**: pick from the folders of that season.
  - **Crear con este título**: create the folder with the detected title.
  - **Otro título**: reply to the bot's message with the correct title.
  - **Dejar sin mover**: leave the file in `completed/`.
- Once a series folder exists, later episodes are moved automatically, without questions.
- If you create the folder first with `/nueva`, no question is asked at all.

### Albums

When you forward several files at once, Telegram sends them as an album. If they share the same detected series title, the bot asks **one** question for the whole album, and your answer moves every file to its own season folder. Files that finish after you answer are moved directly if the folder already exists.

---

## Requirements

- Docker and Docker Compose (or Portainer).
- A Telegram API ID and hash, and a bot token from [@BotFather](https://t.me/BotFather).
- A storage volume for the library and one for the download folder.

The published image is built for `linux/arm64` only.

---

## Installation

### Docker image

```
ghcr.io/saezmd/telegram-downloader:latest
```

Note: the image name must be lowercase and include `ghcr.io/`.

### Example stack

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
      - LOW_DISK_GB=5
      - DISK_RESERVE_GB=1
      - LIBRARY_DIR=/watch
    volumes:
      - /path/to/library/telegrambot2:/download
      - /path/to/library:/watch
      - /path/to/config:/config
```

Replace the paths and credentials with your own. Keep credentials out of public repositories.

### Updating

1. Pull the new image or rebuild it.
2. In Portainer, use **Update the stack** with **Re-pull** enabled.
3. Send `/version` to confirm the new version.

---

## Configuration

| Variable | Default | Description |
|---|---|---|
| `LOW_DISK_GB` | `5` | Show a warning when free space is below this value (GB). Decimals allowed. |
| `DISK_RESERVE_GB` | `1` | Free space that must remain after a download. Downloads that would leave less are refused. Only applies to files sent through Telegram. |
| `LIBRARY_DIR` | `/mnt/plexmedia` | Root of the library inside the container. It must contain `Series/`, `Peliculas/` and `Books/`. |
| `ORGANIZER_DRY_RUN` | `false` | `true` simulates the organizer without moving files. |
| `ORGANIZER_SRC_FROM` | `/download` | Download path as seen by the bot. |
| `ORGANIZER_SRC_TO` | `/watch/telegrambot2` | The same folder as seen through the library mount. |
| `ORGANIZER_PENDING_FILE` | `/config/pending_series.json` | File where pending questions are stored. |

The library and the download folder should be on the same disk. Moving files between two different mounts makes Linux copy the whole file, which is slow and can fill the disk.

---

## Changelog

### 1.0.3

- New `/nueva <name>` command to create series folders before downloading.
- New `/borrar` command with confirmation, for series folders and movies/files.
- New `/espacio` command showing free, used and total disk space.
- Albums: one organization question per album instead of one per file.
- Fixed: the answer to a question button could fail with `QUERY_ID_INVALID` and leave the bot silent. Buttons are now acknowledged before the work starts.
- Fixed: summary messages were not updated after a question was answered.
- Fixed: pending questions from the previous format are converted automatically.
- Fixed: `/delrenamegroup` pointed to the wrong handler.
- Help texts updated in English and Spanish.

### 1.0.2

- Free space in every "Download completed" message.
- Low disk space warning (`LOW_DISK_GB`).
- Refusal of downloads that do not fit (`DISK_RESERVE_GB`).
- Integrated organizer with interactive questions for unknown series.
- Pending questions stored in `/config`.
- Image size reduced from about 1.6 GB to about 640 MB (`python:3.12-slim`).
- Weekly image rebuild to keep `yt-dlp` up to date.

---

## Credits

- Original project: [jsavargas/telegram-downloader](https://github.com/jsavargas/telegram-downloader)
- Pyrogram, yt-dlp and guessit.

## License

Same license as the original project. Check the upstream repository before redistributing.


Built on [jsavargas/telegram-downloader](https://github.com/jsavargas/telegram-downloader). Check the upstream repository for its license and base documentation.
