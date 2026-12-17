# Hyperion Room View

A live view of what every speaker connected to an AudioControl Hyperion APR-16 is playing, for any source.
It reads the processor's own level meters, the levels after Dirac, bass management and the upmixer, so it
works the same for a PS5, an Apple TV, a streamer or a media player.

> **Status: early development.** The room view, setup page, moving the subs and packaged builds all work.
> A layout for the Unfolded Circle remote and Soundstage support come next.

## What it does today

- Draws your room from above with every speaker where it stands, placed by the speaker type the Hyperion
  reports, whatever output it is wired to.
- A setup page to draw any output at a chosen spot (Mapped mode), and **Move subs** to drag the subs to
  where they stand. Settings are saved and every open page follows them.
- Two views: **Meters** (a level bar with peak hold on each speaker) and **Glow** (each speaker a light that
  brightens with its level and turns red when it clips).
- Shows a live level for every output in use, about 10 times a second, with a held peak and a clip warning
  that stays on for two seconds.
- Opens the processor's meter stream only while a page is open, and closes it shortly after the last one goes.
- Works alongside the Home Assistant integration's level meters: both can run at once.

## Installing

There are three ways to run it. Whichever you choose, open the room view in a browser; the first time, it
asks for your Hyperion's address and tests it before saving.

### The program (Windows, macOS, Linux)

1. From the [releases page](https://github.com/fattykidd/hyperion-roomview/releases), download the file for
   your computer (`windows-x64`, `macos-arm64` or `linux-x64`) and unpack it.
2. Start `hyperion-roomview`. A window shows what it is doing, and the room view opens in your browser.
   Close the window to stop it.

The programs aren't signed, so the first start needs one extra step:

- **Windows:** if SmartScreen says it "protected your PC", choose **More info → Run anyway**.
- **macOS:** right-click the program, choose **Open**, then **Open** again.

Settings are kept in your own settings folder: `%APPDATA%\hyperion-roomview` on Windows,
`~/Library/Application Support/hyperion-roomview` on macOS, `~/.config/hyperion-roomview` on Linux.

### Docker

Put [`compose.yaml`](compose.yaml) in a folder, then:

```sh
docker compose pull
docker compose up -d
```

Open `http://<server address>:8780`. Settings are kept in `./data` beside `compose.yaml`. To fix the
address in the file instead of setting it on the page, copy [`.env.example`](.env.example) to `.env` and set
`HYPERION_HOST`.

### From the source

With [uv](https://docs.astral.sh/uv/) installed, in a clone of this repository:

```sh
uv run hyperion-roomview
```

### Settings

All are optional.

| Setting | Command line | Environment | Default |
|---|---|---|---|
| The Hyperion's address (locks the setup page's field) | `--hyperion` | `HYPERION_HOST` | set on the page |
| Port the page is served on | `--port` | `ROOMVIEW_PORT` | `8780` |
| Folder for saved settings | `--data` | `ROOMVIEW_DATA` | see above |
| How much to log | `--log-level` | `LOG_LEVEL` | `info` |
| Open the browser on start | `--open-browser` / `--no-open-browser` | | the program only |

## Development

```sh
uv sync
uv run pytest
```

Releases: push a version tag (`v0.1.0`, or `v0.1.0-beta.1` for a pre-release). GitHub Actions then builds
the programs and attaches them to the release, and publishes the Docker image to
`ghcr.io/fattykidd/hyperion-roomview`. To build the program locally:

```sh
uv run --with pyinstaller pyinstaller packaging/hyperion-roomview.spec
```

## Credits

- The Hyperion protocol work (level-meter stream and live state) comes from
  [ha-hyperion-apr16](https://github.com/fattykidd/ha-hyperion-apr16), the Home Assistant integration
  for the APR-16.
- The idea of a live room view comes from [Soundstage](https://github.com/fattykidd/soundstage), which shows
  Atmos objects and channels during Jellyfin playback and will become an optional source here.

Not affiliated with or endorsed by AudioControl. Hyperion and APR-16 are AudioControl's names for their product.

## License

MIT
