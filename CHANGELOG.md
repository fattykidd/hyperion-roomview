# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- The Hyperion's address can be set on the setup page, with a **Test connection** button, so no
  configuration file is needed. On first start the room view opens the setup page to ask for it. An address
  from `HYPERION_HOST` or `--hyperion` still wins and is shown locked.
- Stand-alone programs for Windows, macOS and Linux, built for each release. They open the room view in the
  browser and keep their settings in the user's own settings folder.
- Docker image for amd64 and arm64 on the GitHub Container Registry, published for each release.
- `--version`.
- Setup page (`/setup`): every output with the Hyperion's name, type and role, and how it is drawn. In
  **Mapped** mode any output can be drawn at a chosen spot (including wides, transducer seats, or not at
  all), starting from its type; **By type** follows the Hyperion.
- **Move subs** on the room view: drag the subs (or use the arrow keys) to where they stand, or put them
  back on their default spots.
- Settings are saved in `config.json` in a data folder (`./data` beside `compose.yaml` in Docker) and every
  open page updates as soon as they change.
- Tactile transducers mapped to a seat are drawn in a strip under the room.
- Room view: each speaker is drawn where it stands, from the type the Hyperion reports for it, whatever
  output it is on. Overhead speakers have dashed outlines, and subs are spread around the room in output
  order.
- Meters and Glow views. In Glow each speaker is a light that brightens with its level and turns red on a
  clip. The choice is remembered in the browser.
- Levels fade from one reading to the next (100 ms), so the motion is smooth at 10 readings a second.
- A speaker whose type this version doesn't know still has its meter in the list, and its type is logged.
- Live level meters for every output in use on the Hyperion, with peak hold, a two-second clip warning and
  a Reset Peaks button.
- Output names and types follow the Hyperion's speaker set-up, on any of its 20 outputs.
- The meter stream runs only while a page is open.
- Docker image and `compose.yaml`; runs without Docker through `uv run`.
