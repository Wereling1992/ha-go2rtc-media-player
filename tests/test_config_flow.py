"""Tests for the config and options flows."""

from __future__ import annotations

from typing import Any

import pytest
from homeassistant import config_entries
from homeassistant.const import CONF_NAME
from homeassistant.data_entry_flow import AbortFlow, FlowResultType

from custom_components.go2rtc_media_player import config_flow
from custom_components.go2rtc_media_player.config_flow import (
    Go2rtcMediaPlayerConfigFlow,
    Go2rtcMediaPlayerOptionsFlow,
)
from custom_components.go2rtc_media_player.const import (
    CONF_AUDIO,
    CONF_STREAM,
    CONF_URL,
    DEFAULT_URL,
    DOMAIN,
)


class FakeEntry:
    """Minimal config entry."""

    def __init__(
        self,
        data: dict[str, Any],
        options: dict[str, Any] | None = None,
        title: str = "Front door",
        unique_id: str = "old",
        entry_id: str = "entry1",
    ) -> None:
        self.entry_id = entry_id
        self.data = data
        self.options = options or {}
        self.title = title
        self.unique_id = unique_id
        self.source = "user"


class FakeFlowManager:
    """No flows are ever in progress in tests."""

    def async_progress_by_handler(self, *args: Any, **kwargs: Any) -> list[Any]:
        return []

    def async_abort(self, flow_id: str) -> None:
        return None


class FakeConfigEntries:
    """Config entry registry with just what the flows touch."""

    def __init__(self, entries: list[FakeEntry] | None = None) -> None:
        self.entries = list(entries or [])
        self.updated: list[tuple[FakeEntry, dict[str, Any]]] = []
        self.flow = FakeFlowManager()

    def async_entries(self, domain: str | None = None) -> list[FakeEntry]:
        return list(self.entries)

    def async_entry_for_domain_unique_id(
        self, domain: str, unique_id: str
    ) -> FakeEntry | None:
        for entry in self.entries:
            if entry.unique_id == unique_id:
                return entry
        return None

    def async_update_entry(self, entry: FakeEntry, **kwargs: Any) -> bool:
        self.updated.append((entry, kwargs))
        if "title" in kwargs:
            entry.title = kwargs["title"]
        if "unique_id" in kwargs:
            entry.unique_id = kwargs["unique_id"]
        return True


class FakeHass:
    """Just enough hass for the flows."""

    def __init__(self, entries: list[FakeEntry] | None = None) -> None:
        self.config_entries = FakeConfigEntries(entries)
        self.data: dict[str, Any] = {}


ENTRY_DATA = {
    CONF_NAME: "Front door",
    CONF_STREAM: "front_door",
    CONF_AUDIO: "pcmu",
    CONF_URL: DEFAULT_URL,
}


def _make_entry(**overrides: Any) -> FakeEntry:
    data = {**ENTRY_DATA, **overrides}
    return FakeEntry(data, unique_id=f"{data[CONF_URL]}_{data[CONF_STREAM]}")


def _make_config_flow(entries: list[FakeEntry] | None = None) -> Go2rtcMediaPlayerConfigFlow:
    flow = Go2rtcMediaPlayerConfigFlow()
    flow.hass = FakeHass(entries)
    flow.handler = DOMAIN
    flow.context = {}
    return flow


def _make_options_flow(
    entry: FakeEntry, others: list[FakeEntry] | None = None
) -> Go2rtcMediaPlayerOptionsFlow:
    flow = Go2rtcMediaPlayerOptionsFlow(entry)
    flow.hass = FakeHass([entry, *(others or [])])
    flow.handler = entry.entry_id
    flow.context = {}
    return flow


async def _always_ok(hass: Any, url: str) -> bool:
    return True


async def _always_fail(hass: Any, url: str) -> bool:
    return False


@pytest.mark.asyncio
async def test_config_flow_creates_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config_flow, "validate_go2rtc", _always_ok)
    flow = _make_config_flow()

    form = await flow.async_step_user()
    assert form["step_id"] == "user"

    result = await flow.async_step_user(
        {
            CONF_NAME: "  Front door  ",
            CONF_STREAM: " front_door ",
            CONF_AUDIO: "pcmu",
            CONF_URL: "http://127.0.0.1:1984/",
        }
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Front door"
    assert result["data"] == {
        CONF_NAME: "Front door",
        CONF_STREAM: "front_door",
        CONF_AUDIO: "pcmu",
        CONF_URL: "http://127.0.0.1:1984",
    }


@pytest.mark.asyncio
async def test_config_flow_reports_cannot_connect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config_flow, "validate_go2rtc", _always_fail)
    flow = _make_config_flow()

    result = await flow.async_step_user(dict(ENTRY_DATA))

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


@pytest.mark.asyncio
async def test_config_flow_aborts_on_duplicate_stream(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config_flow, "validate_go2rtc", _always_ok)
    existing = _make_entry()
    flow = _make_config_flow([existing])

    with pytest.raises(AbortFlow) as err:
        await flow.async_step_user(dict(ENTRY_DATA))

    assert err.value.reason == "already_configured"


@pytest.mark.asyncio
async def test_options_flow_saves_options_and_syncs_title(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config_flow, "validate_go2rtc", _always_ok)
    entry = _make_entry()
    flow = _make_options_flow(entry)

    form = await flow.async_step_init()
    assert form["step_id"] == "init"

    result = await flow.async_step_init(
        {
            CONF_NAME: "Garden speaker",
            CONF_STREAM: "garden",
            CONF_AUDIO: "pcma",
            CONF_URL: "http://10.0.0.5:1984/",
        }
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == ""
    assert result["data"] == {
        CONF_NAME: "Garden speaker",
        CONF_STREAM: "garden",
        CONF_AUDIO: "pcma",
        CONF_URL: "http://10.0.0.5:1984",
    }
    assert entry.title == "Garden speaker"
    assert entry.unique_id == "http://10.0.0.5:1984_garden"


@pytest.mark.asyncio
async def test_options_flow_rejects_duplicate_stream(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config_flow, "validate_go2rtc", _always_ok)
    entry = _make_entry()
    other = FakeEntry(
        {**ENTRY_DATA, CONF_NAME: "Other"},
        title="Other",
        unique_id=f"{DEFAULT_URL}_front_door",
        entry_id="entry2",
    )
    flow = _make_options_flow(entry, [other])

    result = await flow.async_step_init(
        {
            CONF_NAME: "Front door",
            CONF_STREAM: "front_door",
            CONF_AUDIO: "pcmu",
            CONF_URL: DEFAULT_URL,
        }
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "already_configured"}
    assert entry.title == "Front door"
    assert entry.unique_id == f"{DEFAULT_URL}_front_door"


@pytest.mark.asyncio
async def test_options_flow_reports_cannot_connect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config_flow, "validate_go2rtc", _always_fail)
    entry = _make_entry()
    flow = _make_options_flow(entry)

    result = await flow.async_step_init(dict(ENTRY_DATA))

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


@pytest.mark.asyncio
async def test_options_flow_reads_old_data_only_entry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config_flow, "validate_go2rtc", _always_ok)
    entry = _make_entry()
    entry.options = {}
    flow = _make_options_flow(entry)

    form = await flow.async_step_init()
    defaults = {
        key.schema: key.default()
        for key in form["data_schema"].schema
        if getattr(key, "default", None) is not None
    }

    assert defaults[CONF_NAME] == "Front door"
    assert defaults[CONF_STREAM] == "front_door"
    assert defaults[CONF_AUDIO] == "pcmu"
    assert defaults[CONF_URL] == DEFAULT_URL


@pytest.mark.asyncio
async def test_options_flow_prefers_options_over_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config_flow, "validate_go2rtc", _always_ok)
    entry = _make_entry()
    entry.options = {
        CONF_NAME: "New name",
        CONF_STREAM: "new_stream",
        CONF_AUDIO: "pcma",
        CONF_URL: "http://10.0.0.9:1984",
    }
    flow = _make_options_flow(entry)

    form = await flow.async_step_init()
    defaults = {
        key.schema: key.default()
        for key in form["data_schema"].schema
        if getattr(key, "default", None) is not None
    }

    assert defaults[CONF_NAME] == "New name"
    assert defaults[CONF_STREAM] == "new_stream"
    assert defaults[CONF_AUDIO] == "pcma"
    assert defaults[CONF_URL] == "http://10.0.0.9:1984"


def test_options_flow_is_not_options_flow_with_reload() -> None:
    with_reload = getattr(config_entries, "OptionsFlowWithReload", None)
    assert with_reload is None or not issubclass(
        Go2rtcMediaPlayerOptionsFlow, with_reload
    )
    assert issubclass(Go2rtcMediaPlayerOptionsFlow, config_entries.OptionsFlow)