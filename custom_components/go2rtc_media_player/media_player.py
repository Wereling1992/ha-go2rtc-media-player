"""Media player platform for go2rtc Media Player."""

from __future__ import annotations

import logging
from time import monotonic
from typing import Any

from homeassistant.components import media_source
from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
    async_process_play_media_url,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_NAME
from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later

from .const import (
    CONF_AUDIO,
    CONF_STREAM,
    CONF_URL,
    DOMAIN,
    IDLE_POLL_INTERVAL,
    PLAY_TIMEOUT,
    PLAYING_POLL_INTERVAL,
    POLL_FAILURE_THRESHOLD,
    POLL_TIMEOUT,
)

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the media player from a config entry."""
    async_add_entities([Go2rtcMediaPlayer(hass, entry)])


class Go2rtcMediaPlayer(MediaPlayerEntity):
    """Representation of a go2rtc stream as a media player.

    Plays any audio (TTS, Chime TTS, music, etc.) through the camera
    speaker using go2rtc's backchannel / stream-to-camera feature.

    Volume is not controlled here — adjust it in the camera's own app
    (e.g. Tapo app). go2rtc has no volume API for stream-to-camera.
    """

    _attr_supported_features = (
        MediaPlayerEntityFeature.PLAY_MEDIA
        | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.BROWSE_MEDIA
    )
    _attr_has_entity_name = False
    _attr_device_class = MediaPlayerDeviceClass.SPEAKER
    _attr_icon = "mdi:speaker"

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the media player."""
        self.hass = hass
        self._entry = entry
        # Options hold changes made after setup; fall back to data for old entries.
        data = {**entry.data, **entry.options}

        self._stream: str = data[CONF_STREAM]
        self._audio: str = data[CONF_AUDIO]
        self._url: str = data[CONF_URL].rstrip("/")
        self._attr_name = data[CONF_NAME]
        self._attr_unique_id = entry.entry_id
        self._attr_state = MediaPlayerState.IDLE
        self._attr_available = True
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": data[CONF_NAME],
            "manufacturer": "go2rtc",
            "model": "Media Player",
        }

        self._src: str | None = None
        self._media_url: str | None = None
        self._seen_producer = False
        self._play_started: float | None = None
        self._poll_handle: CALLBACK_TYPE | None = None
        self._poll_failures = 0

    async def async_added_to_hass(self) -> None:
        """Start availability polling once the entity is registered."""
        await super().async_added_to_hass()
        self._schedule_poll(IDLE_POLL_INTERVAL)

    def _cancel_poll(self) -> None:
        """Cancel any pending poll."""
        if self._poll_handle is not None:
            self._poll_handle()
            self._poll_handle = None

    def _schedule_poll(self, delay: float) -> None:
        """Schedule the next poll."""
        self._cancel_poll()
        self._poll_handle = async_call_later(self.hass, delay, self._async_poll_job)

    def _next_poll_interval(self) -> float:
        """Poll quickly while playing, slowly while idle."""
        if self._attr_state == MediaPlayerState.PLAYING:
            return PLAYING_POLL_INTERVAL
        return IDLE_POLL_INTERVAL

    async def _async_poll_job(self, _now: Any) -> None:
        """Run a scheduled poll."""
        self._poll_handle = None
        await self._async_poll()

    def _playing_expired(self) -> bool:
        """Return True when playback outlived the fallback window."""
        return (
            self._play_started is not None
            and monotonic() - self._play_started >= PLAY_TIMEOUT
        )

    def _producer_present(self, body: Any) -> bool | None:
        """Return whether our producer is listed, or None if unreadable.

        Cameras keep their own producer running, and old go2rtc versions may
        omit the ``url`` key entirely, so only a producer carrying our src (or
        media URL) counts.
        """
        if not isinstance(body, dict):
            return None
        stream = body.get(self._stream)
        if not isinstance(stream, dict):
            return None
        producers = stream.get("producers") or []
        if not isinstance(producers, list):
            return None
        if self._src is None:
            return False

        for producer in producers:
            if not isinstance(producer, dict):
                continue
            url = producer.get("url")
            if not isinstance(url, str) or not url:
                continue
            if url == self._src:
                return True
            if self._media_url and self._media_url in url:
                return True
        return False

    async def _async_fetch_streams(self) -> Any:
        """Return the decoded /api/streams body, or None when it is not JSON."""
        session = async_get_clientsession(self.hass)
        async with session.get(f"{self._url}/api/streams", timeout=POLL_TIMEOUT) as resp:
            if resp.status >= 400:
                raise HomeAssistantError(
                    f"go2rtc returned {resp.status} for /api/streams"
                )
            try:
                return await resp.json(content_type=None)
            except Exception:  # noqa: BLE001
                return None

    async def _async_poll(self) -> None:
        """Check availability and, while playing, whether our producer exists."""
        try:
            body = await self._async_fetch_streams()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("go2rtc status poll failed: %s", err)
            self._poll_failures += 1
            if self._poll_failures >= POLL_FAILURE_THRESHOLD:
                self._attr_available = False
            self._schedule_poll(self._next_poll_interval())
            return

        self._poll_failures = 0
        self._attr_available = True

        if self._attr_state == MediaPlayerState.PLAYING:
            producer = self._producer_present(body)
            if producer is True:
                self._seen_producer = True
            elif (producer is False and self._seen_producer) or (
                self._playing_expired()
            ):
                self._set_idle()

        self._schedule_poll(self._next_poll_interval())

    def _set_idle(self) -> None:
        """Forget the current playback and report idle."""
        self._attr_state = MediaPlayerState.IDLE
        self._src = None
        self._media_url = None
        self._seen_producer = False
        self._play_started = None
        self.async_write_ha_state()

    async def async_play_media(
        self, media_type: MediaType | str, media_id: str, **kwargs: Any
    ) -> None:
        """Play media on the camera speaker via go2rtc."""
        # Resolve media_source IDs (e.g. from media browser)
        if media_source.is_media_source_id(media_id):
            sourced = await media_source.async_resolve_media(
                self.hass, media_id, self.entity_id
            )
            media_id = sourced.url

        # Convert relative URLs (TTS /api/tts_proxy/...) to absolute URLs
        media_id = async_process_play_media_url(self.hass, media_id)

        # Always force file mode so ffmpeg transcodes the whole file in realtime
        extra = "#input=file"
        if isinstance(media_type, str) and media_type.startswith("#"):
            extra = media_type

        src = f"ffmpeg:{media_id}#audio={self._audio}{extra}"
        api = f"{self._url}/api/streams"

        _LOGGER.debug("Playing to stream=%s src=%s", self._stream, src)

        self._cancel_poll()
        session = async_get_clientsession(self.hass)

        try:
            async with session.post(
                api,
                params={"dst": self._stream, "src": src},
                timeout=15,
            ) as resp:
                if resp.status >= 400:
                    text = await resp.text()
                    _LOGGER.error(
                        "go2rtc returned %s for stream %s: %s",
                        resp.status,
                        self._stream,
                        text,
                    )
                    self._attr_state = MediaPlayerState.IDLE
                    self.async_write_ha_state()
                    self._schedule_poll(IDLE_POLL_INTERVAL)
                    raise HomeAssistantError(
                        f"go2rtc returned {resp.status} for stream "
                        f"{self._stream}: {text}"
                    )
        except HomeAssistantError:
            raise
        except Exception as err:  # noqa: BLE001
            _LOGGER.error("Failed to play media on %s: %s", self._stream, err)
            self._attr_state = MediaPlayerState.IDLE
            self.async_write_ha_state()
            self._schedule_poll(IDLE_POLL_INTERVAL)
            raise HomeAssistantError(
                f"Failed to play media on {self._stream}: {err}"
            ) from err

        self._attr_state = MediaPlayerState.PLAYING
        self._src = src
        self._media_url = media_id
        self._seen_producer = False
        self._play_started = monotonic()
        self.async_write_ha_state()
        self._schedule_poll(PLAYING_POLL_INTERVAL)

    async def async_media_stop(self) -> None:
        """Stop playback by clearing the source on the stream."""
        self._cancel_poll()
        self._attr_state = MediaPlayerState.IDLE
        self._src = None
        self._media_url = None
        self._seen_producer = False
        self._play_started = None

        api = f"{self._url}/api/streams"
        try:
            session = async_get_clientsession(self.hass)
            async with session.post(
                api,
                params={"dst": self._stream, "src": ""},
                timeout=10,
            ) as resp:
                if resp.status >= 400:
                    _LOGGER.debug("Stop returned %s (often normal)", resp.status)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Stop failed (often harmless): %s", err)

        self.async_write_ha_state()
        self._schedule_poll(IDLE_POLL_INTERVAL)

    async def async_browse_media(
        self,
        media_content_type: str | None = None,
        media_content_id: str | None = None,
    ):
        """Browse media (required by some media browsers / TTS)."""
        return await media_source.async_browse_media(
            self.hass,
            media_content_id,
            content_filter=lambda item: item.media_content_type.startswith("audio/")
            or item.media_content_type
            in (MediaType.MUSIC, MediaType.AUDIO, "music", "audio"),
        )

    async def async_will_remove_from_hass(self) -> None:
        """Cancel background timers when entity is removed."""
        self._cancel_poll()