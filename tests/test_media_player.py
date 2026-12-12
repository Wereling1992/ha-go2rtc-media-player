"""Tests for the media player state machine."""

from __future__ import annotations

import json
from pathlib import Path
from time import monotonic
from typing import Any

import pytest
from homeassistant.components.media_player import MediaPlayerState
from homeassistant.const import CONF_NAME
from homeassistant.exceptions import HomeAssistantError

from custom_components.go2rtc_media_player import media_player
from custom_components.go2rtc_media_player.const import (
    CONF_AUDIO,
    CONF_STREAM,
    CONF_URL,
    DEFAULT_URL,
    IDLE_POLL_INTERVAL,
    PLAY_TIMEOUT,
    PLAYING_POLL_INTERVAL,
    POLL_FAILURE_THRESHOLD,
)
from custom_components.go2rtc_media_player.media_player import Go2rtcMediaPlayer

REPO_ROOT = Path(__file__).resolve().parents[1]
STREAM = "front_door"
MEDIA_URL = "http://example.com/chime.mp3"


class FakeResponse:
    """aiohttp response double."""

    def __init__(
        self,
        status: int = 200,
        body: Any = None,
        text: str = "",
        json_error: Exception | None = None,
    ) -> None:
        self.status = status
        self._body = body
        self._text = text
        self._json_error = json_error

    async def __aenter__(self) -> FakeResponse:
        return self

    async def __aexit__(self, *args: Any) -> bool:
        return False

    async def json(self, content_type: str | None = None) -> Any:
        if self._json_error is not None:
            raise self._json_error
        return self._body

    async def text(self) -> str:
        return self._text


class FakeSession:
    """aiohttp session double."""

    def __init__(self) -> None:
        self.streams: Any = {}
        self.get_error: Exception | None = None
        self.post_status = 200
        self.post_error: Exception | None = None
        self.posts: list[tuple[str, dict[str, Any]]] = []

    def get(self, url: str, timeout: Any = None) -> FakeResponse:
        if self.get_error is not None:
            raise self.get_error
        return FakeResponse(200, body=self.streams)

    def post(
        self, url: str, params: dict[str, Any], timeout: Any = None
    ) -> FakeResponse:
        self.posts.append((url, dict(params)))
        if self.post_error is not None:
            raise self.post_error
        return FakeResponse(self.post_status, text="error body")


class FakeHandle:
    """Cancellable async_call_later handle."""

    def __init__(self, delay: float, callback: Any) -> None:
        self.delay = delay
        self.callback = callback
        self.cancelled = False

    def cancel(self) -> None:
        self.cancelled = True

    def __call__(self) -> None:
        self.cancel()


class FakeScheduler:
    """Records scheduled polls instead of running timers."""

    def __init__(self) -> None:
        self.handles: list[FakeHandle] = []

    def __call__(self, hass: Any, delay: float, callback: Any) -> FakeHandle:
        handle = FakeHandle(delay, callback)
        self.handles.append(handle)
        return handle

    @property
    def last(self) -> FakeHandle:
        return self.handles[-1]


class FakeEntry:
    """Minimal config entry."""

    entry_id = "entry1"

    def __init__(
        self, data: dict[str, Any], options: dict[str, Any] | None = None
    ) -> None:
        self.data = data
        self.options = options or {}


class FakeConfig:
    """Network settings used when resolving media URLs."""

    external_url = "http://homeassistant.local:8123"
    internal_url = "http://homeassistant.local:8123"
    api = None
    components: set[str] = set()


class FakeHass:
    """Just enough hass for the entity."""

    def __init__(self) -> None:
        self.data: dict[str, Any] = {}
        self.config = FakeConfig()


def _entry(**overrides: Any) -> FakeEntry:
    data = {
        CONF_NAME: "Front door",
        CONF_STREAM: STREAM,
        CONF_AUDIO: "pcma",
        CONF_URL: DEFAULT_URL,
    }
    data.update(overrides)
    return FakeEntry(data)


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> tuple[FakeSession, FakeScheduler]:
    session = FakeSession()
    scheduler = FakeScheduler()
    monkeypatch.setattr(
        media_player, "async_get_clientsession", lambda hass: session
    )
    monkeypatch.setattr(media_player, "async_call_later", scheduler)
    return session, scheduler


def _entity(entry: FakeEntry | None = None) -> Go2rtcMediaPlayer:
    entity = Go2rtcMediaPlayer(FakeHass(), entry or _entry())
    entity.async_write_ha_state = lambda: None
    return entity


def _producer_body(url: str) -> dict[str, Any]:
    return {STREAM: {"producers": [{"url": url}]}}


@pytest.mark.asyncio
async def test_play_media_posts_src_and_starts_polling(
    env: tuple[FakeSession, FakeScheduler],
) -> None:
    session, scheduler = env
    entity = _entity()

    await entity.async_play_media("music", MEDIA_URL)

    assert entity.state is MediaPlayerState.PLAYING
    url, params = session.posts[0]
    assert url == f"{DEFAULT_URL}/api/streams"
    assert params["dst"] == STREAM
    assert params["src"] == f"ffmpeg:{MEDIA_URL}#audio=pcma#input=file"
    assert scheduler.last.delay == PLAYING_POLL_INTERVAL


@pytest.mark.asyncio
async def test_play_media_resolves_media_source(
    env: tuple[FakeSession, FakeScheduler],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, _scheduler = env
    entity = _entity()

    class Sourced:
        url = "http://example.com/resolved.mp3"

    async def _resolve(hass: Any, media_id: str, target: Any) -> Sourced:
        return Sourced()

    monkeypatch.setattr(media_player.media_source, "is_media_source_id", lambda x: True)
    monkeypatch.setattr(media_player.media_source, "async_resolve_media", _resolve)

    await entity.async_play_media("music", "media-source://tts/abc")

    assert "resolved.mp3" in session.posts[0][1]["src"]


@pytest.mark.asyncio
async def test_play_post_error_raises_and_goes_idle(
    env: tuple[FakeSession, FakeScheduler],
) -> None:
    session, _scheduler = env
    session.post_status = 500
    entity = _entity()

    with pytest.raises(HomeAssistantError, match="500"):
        await entity.async_play_media("music", MEDIA_URL)

    assert entity.state is MediaPlayerState.IDLE


@pytest.mark.asyncio
async def test_play_exception_raises_and_goes_idle(
    env: tuple[FakeSession, FakeScheduler],
) -> None:
    session, _scheduler = env
    session.post_error = RuntimeError("network down")
    entity = _entity()

    with pytest.raises(HomeAssistantError, match="network down"):
        await entity.async_play_media("music", MEDIA_URL)

    assert entity.state is MediaPlayerState.IDLE


@pytest.mark.asyncio
async def test_producer_seen_then_gone_goes_idle_early(
    env: tuple[FakeSession, FakeScheduler],
) -> None:
    session, _scheduler = env
    entity = _entity()
    await entity.async_play_media("music", MEDIA_URL)

    session.streams = _producer_body(entity._src or "")
    await entity._async_poll()
    assert entity.state is MediaPlayerState.PLAYING
    assert entity._seen_producer is True

    session.streams = {STREAM: {"producers": []}}
    await entity._async_poll()
    assert entity.state is MediaPlayerState.IDLE


@pytest.mark.asyncio
async def test_unseen_producer_keeps_playing_until_timeout(
    env: tuple[FakeSession, FakeScheduler],
) -> None:
    session, _scheduler = env
    entity = _entity()
    await entity.async_play_media("music", MEDIA_URL)

    session.streams = _producer_body("rtsp://camera/own-stream")
    entity._play_started = monotonic() - (PLAY_TIMEOUT - 1)
    await entity._async_poll()
    assert entity.state is MediaPlayerState.PLAYING

    entity._play_started = monotonic() - (PLAY_TIMEOUT + 1)
    await entity._async_poll()
    assert entity.state is MediaPlayerState.IDLE


@pytest.mark.asyncio
async def test_stop_never_revives_playing(
    env: tuple[FakeSession, FakeScheduler],
) -> None:
    session, _scheduler = env
    entity = _entity()
    await entity.async_play_media("music", MEDIA_URL)
    src = entity._src

    await entity.async_media_stop()
    assert entity.state is MediaPlayerState.IDLE
    assert entity._src is None

    session.streams = _producer_body(src or "")
    await entity._async_poll()
    assert entity.state is MediaPlayerState.IDLE


@pytest.mark.asyncio
async def test_availability_needs_three_failures(
    env: tuple[FakeSession, FakeScheduler],
) -> None:
    session, _scheduler = env
    session.get_error = RuntimeError("offline")
    entity = _entity()

    for _ in range(POLL_FAILURE_THRESHOLD - 1):
        await entity._async_poll()
    assert entity.available is True

    await entity._async_poll()
    assert entity.available is False

    session.get_error = None
    session.streams = {}
    await entity._async_poll()
    assert entity.available is True


@pytest.mark.asyncio
async def test_unreadable_body_degrades_without_idle(
    env: tuple[FakeSession, FakeScheduler],
) -> None:
    session, _scheduler = env
    entity = _entity()
    await entity.async_play_media("music", MEDIA_URL)
    entity._play_started = monotonic()

    session.streams = []
    await entity._async_poll()
    assert entity.state is MediaPlayerState.PLAYING
    assert entity.available is True


@pytest.mark.asyncio
async def test_producer_without_url_is_not_matched(
    env: tuple[FakeSession, FakeScheduler],
) -> None:
    session, _scheduler = env
    entity = _entity()
    await entity.async_play_media("music", MEDIA_URL)
    entity._play_started = monotonic()

    session.streams = {STREAM: {"producers": [{"medias": ["audio"]}]}}
    await entity._async_poll()
    assert entity.state is MediaPlayerState.PLAYING
    assert entity._seen_producer is False


@pytest.mark.asyncio
async def test_producer_url_containing_media_url_matches(
    env: tuple[FakeSession, FakeScheduler],
) -> None:
    session, _scheduler = env
    entity = _entity()
    await entity.async_play_media("music", MEDIA_URL)

    session.streams = {
        STREAM: {"producers": [{"url": f"ffmpeg:{MEDIA_URL}#audio=pcma"}]}
    }
    await entity._async_poll()
    assert entity._seen_producer is True


@pytest.mark.asyncio
async def test_remove_from_hass_cancels_poll(
    env: tuple[FakeSession, FakeScheduler],
) -> None:
    _session, scheduler = env
    entity = _entity()
    await entity.async_play_media("music", MEDIA_URL)
    handle = scheduler.last

    await entity.async_will_remove_from_hass()

    assert handle.cancelled is True
    assert entity._poll_handle is None


@pytest.mark.asyncio
async def test_idle_poll_uses_slow_interval(
    env: tuple[FakeSession, FakeScheduler],
) -> None:
    _session, scheduler = env
    entity = _entity()

    await entity._async_poll()

    assert scheduler.last.delay == IDLE_POLL_INTERVAL


def test_options_override_data() -> None:
    entry = FakeEntry(
        {
            CONF_NAME: "Front door",
            CONF_STREAM: "old_stream",
            CONF_AUDIO: "pcma",
            CONF_URL: DEFAULT_URL,
        },
        options={
            CONF_STREAM: "new_stream",
            CONF_AUDIO: "pcmu",
            CONF_URL: "http://10.0.0.5:1984",
        },
    )

    entity = _entity(entry)

    assert entity._stream == "new_stream"
    assert entity._audio == "pcmu"
    assert entity._url == "http://10.0.0.5:1984"


def test_entity_unique_id_stays_entry_id() -> None:
    entry = _entry()
    entity = _entity(entry)

    assert entity.unique_id == entry.entry_id


def test_translations_match_strings() -> None:
    component = REPO_ROOT / "custom_components" / "go2rtc_media_player"
    strings = json.loads((component / "strings.json").read_text())
    english = json.loads((component / "translations" / "en.json").read_text())

    assert english == strings