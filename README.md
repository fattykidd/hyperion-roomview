# Hyperion Room View

A live view of what every speaker connected to an AudioControl Hyperion APR-16 is playing, for any source.
It reads the processor's own level meters, the levels after Dirac, bass management and the upmixer, so it
works the same for a PS5, an Apple TV, a streamer or a media player.

> **Status: early development (step 3 of 5).** The room view, setup page and moving the subs all work.
> Packaged builds (Docker image, Windows/macOS/Linux programs) and Soundstage support come next.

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

## Running it

### Docker

```sh
cp .env.example .env      # then set HYPERION_HOST to your Hyperion's address
docker compose up -d --build
```

Open `http://<server address>:8780` in a browser. Settings made on the page are kept in `./data`.

### Without Docker

With [uv](https://docs.astral.sh/uv/) installed:

```sh
uv run hyperion-roomview --hyperion 192.168.x.x
```

### Settings

| Setting | Command line | Environment | Default |
|---|---|---|---|
| The Hyperion's address | `--hyperion` | `HYPERION_HOST` | (required) |
| Port the page is served on | `--port` | `ROOMVIEW_PORT` | `8780` |
| Folder for saved settings | `--data` | `ROOMVIEW_DATA` | `./data` |
| How much to log | `--log-level` | `LOG_LEVEL` | `info` |

## Development

```sh
uv sync
uv run pytest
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
