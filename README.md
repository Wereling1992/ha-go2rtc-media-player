<img src="custom_components/go2rtc_media_player/brand/icon@2x.png" width="128" alt="go2rtc Media Player icon">

# go2rtc Media Player

Home Assistant custom integration that turns any go2rtc camera stream with two-way audio into a **media player**, so you can play TTS, Chime TTS, music, or any audio file through the camera speaker. Configured entirely from the UI, no YAML required.

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![CI](https://github.com/Wereling1992/ha-go2rtc-media-player/actions/workflows/ci.yml/badge.svg)](https://github.com/Wereling1992/ha-go2rtc-media-player/actions/workflows/ci.yml)
[![GitHub Release](https://img.shields.io/github/v/release/Wereling1992/ha-go2rtc-media-player)](https://github.com/Wereling1992/ha-go2rtc-media-player/releases)
[![License](https://img.shields.io/github/license/Wereling1992/ha-go2rtc-media-player.svg)](LICENSE)

- **Data source:** your own go2rtc instance (local network, no cloud service)
- **Minimum Home Assistant version:** 2024.1

Documentation is also available in [繁體中文](README.zh-HK.md).

## Features

- **UI-based setup**: add a player, then change its name, stream, or codec later, entirely from the UI.
- **Validated options**: saving checks that go2rtc is reachable and that no other player already uses the same stream.
- **Real playback state**: the state follows go2rtc's producer list instead of guessing from the API call (details in the FAQ).
- **Unavailable when go2rtc is down**: the entity greys out after three failed checks and recovers automatically.
- **Works everywhere**: `media_player.play_media`, TTS, Chime TTS, Music Assistant, and the media browser.
- **Official go2rtc API**: uses the [Stream to camera](https://go2rtc.org/internal/streams/#stream-to-camera) endpoint.

## Installation

### HACS (Recommended)

1. Open **HACS** → **Integrations**
2. Click the three dots (⋮) → **Custom repositories**
3. Add the following repository and select category **Integration**:
   ```
   https://github.com/Wereling1992/ha-go2rtc-media-player
   ```
4. Search for **go2rtc Media Player** and download it
5. Restart Home Assistant
6. Go to **Settings → Devices & Services → Add Integration** and search for **go2rtc Media Player**

### Manual Installation

1. Download the latest [Release](https://github.com/Wereling1992/ha-go2rtc-media-player/releases)
2. Copy the `custom_components/go2rtc_media_player` folder into your Home Assistant `config/custom_components/` directory
3. Restart Home Assistant
4. Add the integration from the UI

## Configuration

1. Go to **Settings → Devices & Services**
2. Click **+ Add Integration**
3. Search for **go2rtc Media Player**
4. Fill in the form:

| Field               | Example                  | Description                              |
|---------------------|--------------------------|------------------------------------------|
| Name                | Front Door Speaker       | Friendly name                            |
| go2rtc stream name  | front_door               | Must match the name in go2rtc            |
| Audio codec         | pcma                     | One of `pcma` (default), `pcmu`, `pcma/8000`, `pcmu/8000`, `opus` |
| go2rtc base URL     | http://127.0.0.1:1984    | Change only if go2rtc is not on the same machine |

You will get a new entity, e.g. `media_player.front_door_speaker`. To edit it later, open the integration and use the **gear (options)** icon; saving validates go2rtc and the stream again before it applies.

## Requirements

1. [go2rtc](https://github.com/AlexxIT/go2rtc) is running and reachable
2. Your camera stream is already defined in go2rtc **and supports two-way audio**
3. You know the audio codec the camera expects on the backchannel

### Supported Cameras (Examples)

| Brand / Protocol              | Typical codec          |
|-------------------------------|------------------------|
| Tapo (`tapo://`)              | `pcma`                 |
| Reolink                       | `pcmu/8000` or `pcma`  |
| Dahua / Amcrest               | `pcma`                 |
| Hikvision (ISAPI)             | `pcma`                 |
| Generic RTSP with backchannel | Check go2rtc probe     |

> **Important for Tapo**
> The stream **must** include a `tapo://` source. Pure RTSP does **not** expose the backchannel on Tapo cameras.

## Automation Example

Announce something through the camera speaker every morning at 8:00 (replace the entity ID with your player):

```yaml
automation:
  - alias: "Morning announcement"
    trigger:
      - platform: time
        at: "08:00:00"
    action:
      - service: tts.speak
        target:
          entity_id: media_player.front_door_speaker
        data:
          media_player_entity_id: media_player.front_door_speaker
          message: "Good morning"
```

## Troubleshooting

- **No sound on the camera**: open the go2rtc Web UI → your stream → **Info / Probe** and confirm a line like `audio, sendonly, PCMA/8000`; then test **Play Audio** in the go2rtc Web UI.
- **go2rtc Web UI works but Home Assistant does not**: check the Home Assistant log for `go2rtc_media_player`.

Enable debug logging for the integration:

```yaml
logger:
  default: info
  logs:
    custom_components.go2rtc_media_player: debug
```

## FAQ

### Why is there no volume control in Home Assistant?

go2rtc's stream-to-camera API has no volume parameter.
Software volume filters via ffmpeg often break audio on cameras (especially Tapo).

Adjust the speaker volume in the camera's own app instead:

- **Tapo**: Tapo app → camera settings → sound / speaker volume
- Other brands: manufacturer app or camera web UI

Chime TTS also has its own volume / gain options if you need louder or quieter announcements.

### Why does the player stay on "Playing"?

go2rtc does not send an event when a file finishes playing, so the
integration watches the stream's producer list instead:

- State becomes **Playing** when go2rtc accepts the audio source
- While playing, the integration polls `/api/streams` every 5 seconds
- State returns to **Idle** as soon as the player's own producer disappears
  from the stream after having been seen
- If the producer is never seen, state returns to **Idle** after about
  60 seconds as a fallback
- State returns to **Idle** immediately when you call
  `media_player.media_stop`, and never goes back to **Playing** afterwards
- If go2rtc cannot be reached for three consecutive polls, the entity
  becomes **Unavailable** until it responds again

Long files, or a go2rtc version that only lists the producer briefly, can
therefore show **Playing** a little longer than the audio actually lasts.
Short TTS clips often finish before the next poll; the state is only a
close indicator, not a frame-accurate one.

### What happens when playback fails?

If go2rtc rejects the play request (HTTP 400 or higher) or cannot be
reached at all, `media_player.play_media` raises an error so the
service call fails visibly. The entity returns to **Idle** first, and the
error is logged.

### Tapo camera has no sound

1. The go2rtc stream **must** include a `tapo://` source (not only `rtsp://`)
2. Confirm probe shows `audio, sendonly, PCMA/8000`
3. Use audio codec `pcma`
4. Enable **Third-Party Compatibility** in the Tapo app (Lab section) if needed

## Credits

Inspired by the media_player platform in [AlexxIT/WebRTC](https://github.com/AlexxIT/WebRTC).
Uses the public go2rtc Stream-to-camera API.

## License

MIT. See [LICENSE](LICENSE).
