"""Custom component for Bakalari API."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from datetime import time
from functools import partial
import logging
from typing import Any

from async_bakalari_api import configure_logging
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import (
    CoreState,
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .absence_command import (
    DEFAULT_REASON,
    AbsenceRequest,
    describe,
    parse_absence_command,
)
from .api import BakalariClient
from .children import ChildrenIndex
from .const import (
    CONF_ACCESS_TOKEN,
    CONF_CHILDREN,
    CONF_CREDENTIALS,
    CONF_REFRESH_TOKEN,
    DOMAIN,
    ISSUE_MULTIPLE_CONFIG_ENTRIES,
    MANUFACTURER,
    MODEL,
    PLATFORMS,
    SW_VERSION,
)
from .coordinator_absence import BakalariAbsenceCoordinator
from .coordinator_events import BakalariEventsCoordinator, class_store
from .coordinator_homeworks import BakalariHomeworksCoordinator
from .coordinator_marks import BakalariMarksCoordinator
from .coordinator_messages import BakalariMessagesCoordinator
from .coordinator_noticeboard import BakalariNoticeboardCoordinator
from .coordinator_timetable import BakalariTimetableCoordinator
from .seen import SeenMessages
from .utils import device_ident, ensure_children_dict

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

MESSAGE_SCHEMA = vol.Schema(
    {vol.Required("message_id"): cv.string, vol.Optional("child_key"): cv.string}
)
SEND_ABSENCE_SCHEMA = vol.Schema(
    {
        vol.Optional("child_key"): cv.string,
        vol.Exclusive("command", "when"): cv.string,
        vol.Exclusive("start", "when"): cv.datetime,
        vol.Optional("end"): cv.datetime,
        vol.Optional("reason"): cv.string,
        vol.Optional("today"): cv.date,
        vol.Optional("confirm", default=False): cv.boolean,
    }
)
_TEXT = vol.All(cv.string, vol.Strip, vol.Length(min=1))
SEND_MESSAGE_SCHEMA = vol.Schema(
    {
        vol.Optional("child_key"): cv.string,
        vol.Required("to"): _TEXT,
        vol.Required("title"): _TEXT,
        vol.Required("text"): _TEXT,
        vol.Optional("confirm", default=False): cv.boolean,
    }
)
SERVICE_SCHEMAS = {
    "mark_message_as_seen": MESSAGE_SCHEMA,
    "confirm_message": MESSAGE_SCHEMA,
    "send_absence": SEND_ABSENCE_SCHEMA,
    "send_message": SEND_MESSAGE_SCHEMA,
}
RESPONSE_ONLY = {"send_absence", "send_message"}


class CustomFormatter(logging.Formatter):
    """Custom formater for module."""

    black = "\u001b[30m"
    yellow = "\u001b[33m"
    red = "\u001b[31m"
    bold_red = "\x1b[31;1m"
    reset = "\u001b[0m"
    green = "\u001b[32m"
    grey = "\u001b[30m"
    blue = "\u001b[34m"
    magenta = "\u001b[35m"
    cyan = "\u001b[36m"
    white = "\u001b[37m"

    _format = f"%(asctime)s - %(levelname)s [%(name)s] %(funcName)s{reset}\nMessage: %(message)s)"
    dateformat = "%d/%m/%Y %H:%M:%S"

    FORMATS = {
        logging.DEBUG: blue + _format + reset,
        logging.INFO: green + _format + reset,
        logging.WARNING: yellow + _format + reset,
        logging.ERROR: bold_red + _format + reset,
        logging.CRITICAL: bold_red + _format + reset,
    }

    def format(self, record):
        """Format string."""

        log_fmt = self.FORMATS.get(record.levelno)
        formatter = logging.Formatter(log_fmt, datefmt=self.dateformat)
        return formatter.format(record)


async def async_setup(hass: HomeAssistant, config) -> bool:
    """Set up the Bakalari component."""

    _dev_console_handler_for(
        logging.getLogger("custom_components.bakalari"), CustomFormatter()
    )
    hass.data.setdefault(DOMAIN, {})
    return True


def _dev_console_handler_for(
    logger: logging.Logger, formatter: logging.Formatter | None
) -> None:
    """Přidej konzolový handler jen když žádný není – vhodné pro lokální skripty, NE pro HA."""
    # pokud už nějaké handlery existují (na loggeru NEBO u předků), nedělej nic
    # if logger.hasHandlers():
    #     return
    existing = [h for h in logger.handlers if getattr(h, "_bakalari_dev", False)]
    if existing:
        if formatter is not None:
            existing[0].setFormatter(formatter)
        logger.propagate = False
        configure_logging(logger.getEffectiveLevel())
        return

    h = logging.StreamHandler()  # default: stderr
    if formatter is None:
        formatter = logging.Formatter("[%(levelname)s] %(name)s: %(message)s")
    h.setFormatter(formatter)
    h._bakalari_dev = True  # pyright: ignore[reportAttributeAccessIssue]

    # level nech na loggeru; handler level nenech NOTSET explicitně – zbytečné
    logger.addHandler(h)
    # Zachovej propagaci, ať se to dá přesměrovat nadřazeným loggerem, pokud se objeví.
    logger.propagate = False
    configure_logging(logger.getEffectiveLevel())


def _register_devices(
    hass: HomeAssistant, entry: ConfigEntry, children: ChildrenIndex
) -> None:
    """Register one device per child in the device registry."""
    devreg = dr.async_get(hass)
    for child in children.children:
        devreg.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={device_ident(entry.entry_id, child.key)},
            manufacturer=MANUFACTURER,
            name=f"Bakaláři – {child.display_name}",
            model=MODEL,
            sw_version=SW_VERSION,
        )


def _runtime_data(hass: HomeAssistant) -> dict[str, Any]:
    """Return the runtime data (coordinators, clients) the services act on.

    The services are domain-wide, so they are resolved at call time against
    the first configured entry that is loaded. With a single entry, which is
    all the manifest allows, that is simply the entry.
    """
    loaded: dict[str, dict[str, Any]] = hass.data.get(DOMAIN, {})
    for entry in hass.config_entries.async_entries(
        DOMAIN, include_ignore=False, include_disabled=False
    ):
        if entry.entry_id in loaded:
            return loaded[entry.entry_id]
    msg = "Integrace Bakaláři není načtena."
    raise HomeAssistantError(msg)


async def _srv_mark_seen(hass: HomeAssistant, call: ServiceCall) -> None:
    coord = _runtime_data(hass)["marks"]
    await coord.async_mark_seen(call.data["mark_id"], call.data.get("child_key"))
    await coord.async_request_refresh()


def _child_key(data: dict[str, Any], call: ServiceCall) -> str:
    """Return the child an action is for, the first one by default."""
    clients: dict[str, BakalariClient] = data["clients"]
    child_key = call.data.get("child_key") or next(iter(clients), None)
    if child_key not in clients:
        raise HomeAssistantError("Dítě v integraci Bakaláři neexistuje.")
    return child_key


async def _srv_mark_message_seen(hass: HomeAssistant, call: ServiceCall) -> None:
    data = _runtime_data(hass)
    await data["messages"].async_mark_message_seen(
        call.data["message_id"], _child_key(data, call)
    )
    await data["messages"].async_refresh()


async def _srv_confirm_message(hass: HomeAssistant, call: ServiceCall) -> None:
    data = _runtime_data(hass)
    client: BakalariClient = data["clients"][_child_key(data, call)]
    await client.async_confirm_message(call.data["message_id"])
    await data["messages"].async_refresh()


def _absence_request(call: ServiceCall) -> AbsenceRequest:
    """Build the absence from `command` text, or from `start`/`end`/`reason`."""
    tz = dt_util.get_default_time_zone()
    if command := call.data.get("command"):
        today = call.data.get("today") or dt_util.now().date()
        return parse_absence_command(command, today, tz)
    start, end = call.data.get("start"), call.data.get("end")
    if start is None or end is None:
        raise ValueError("Chybí, kdy: zadej command, nebo start a end.")
    start = start if start.tzinfo else start.replace(tzinfo=tz)
    end = end if end.tzinfo else end.replace(tzinfo=tz)
    if end <= start:
        raise ValueError("Konec je před začátkem.")
    local_start, local_end = dt_util.as_local(start), dt_util.as_local(end)
    return AbsenceRequest(
        start=local_start,
        end=local_end,
        reason=call.data.get("reason") or DEFAULT_REASON,
        whole_day=local_start.time() == time(0, 0)
        and local_end.time() == time(23, 59, 59),
    )


async def _srv_send_absence(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Preview (default) or send an absence. Refusals are answers, not errors."""
    data = _runtime_data(hass)
    child_key = _child_key(data, call)
    child = data["children"].child_by_key(child_key).short_name
    try:
        request = _absence_request(call)
    except ValueError as err:
        return {"status": "refused", "message": str(err), "child": child}
    client: BakalariClient = data["clients"][child_key]
    if call.data["confirm"]:
        result = await client.async_send_absence(
            request.start, request.end, request.reason
        )
    else:
        result = await client.async_absence_draft(request.start, request.end)
    return {
        **result,
        "child": child,
        "start": request.start.isoformat(),
        "end": request.end.isoformat(),
        "whole_day": request.whole_day,
        "reason": request.reason,
        "summary": describe(request, child),
    }


async def _srv_send_message(hass: HomeAssistant, call: ServiceCall) -> ServiceResponse:
    """Preview (default) or send a message to one teacher."""
    data = _runtime_data(hass)
    child_key = _child_key(data, call)
    client: BakalariClient = data["clients"][child_key]
    to, title, text = call.data["to"], call.data["title"], call.data["text"]
    act = (
        client.async_send_message
        if call.data["confirm"]
        else client.async_message_draft
    )
    return {
        **await act(to, title, text),
        "child": data["children"].child_by_key(child_key).short_name,
        "title": title,
        "text": text,
    }


async def _srv_refresh(
    hass: HomeAssistant, coordinator: str, _call: ServiceCall
) -> None:
    await _runtime_data(hass)[coordinator].async_refresh()


async def _srv_sign_marks(hass: HomeAssistant, call: ServiceCall) -> None:
    child_key = call.data["child_key"]
    coord: BakalariMarksCoordinator = _runtime_data(hass)["marks"]
    try:
        await coord.async_sign_marks(child_key, call.data["subjects"])
    except Exception as err:
        msg = f"Nepodařilo se podepsat známky pro {child_key}: {err}"
        raise HomeAssistantError(msg) from err
    else:
        await coord.async_refresh()


def _service_handlers(
    hass: HomeAssistant,
) -> dict[str, Callable[[ServiceCall], Coroutine[Any, Any, ServiceResponse | None]]]:
    """Map service names to handlers bound to this Home Assistant instance."""
    return {
        "mark_as_seen": partial(_srv_mark_seen, hass),
        "refresh": partial(_srv_refresh, hass, "marks"),
        "mark_message_as_seen": partial(_srv_mark_message_seen, hass),
        "confirm_message": partial(_srv_confirm_message, hass),
        "refresh_messages": partial(_srv_refresh, hass, "messages"),
        "refresh_timetable": partial(_srv_refresh, hass, "timetable"),
        "refresh_absence": partial(_srv_refresh, hass, "absence"),
        "refresh_homeworks": partial(_srv_refresh, hass, "homeworks"),
        "refresh_events": partial(_srv_refresh, hass, "events"),
        "sign_all_marks": partial(_srv_sign_marks, hass),
        "send_absence": partial(_srv_send_absence, hass),
        "send_message": partial(_srv_send_message, hass),
    }


def _register_services(hass: HomeAssistant) -> None:
    """Register the integration services once per Home Assistant instance."""
    for name, handler in _service_handlers(hass).items():
        if not hass.services.has_service(DOMAIN, name):
            hass.services.async_register(
                DOMAIN,
                name,
                handler,
                schema=SERVICE_SCHEMAS.get(name),
                supports_response=SupportsResponse.ONLY
                if name in RESPONSE_ONLY
                else SupportsResponse.NONE,
            )


@callback
def _unregister_services(hass: HomeAssistant) -> None:
    """Remove the services once no entry is loaded any more."""
    if hass.data.get(DOMAIN):
        return
    for name in _service_handlers(hass):
        hass.services.async_remove(DOMAIN, name)


def _register_websocket(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Register WebSocket API commands."""

    @websocket_api.websocket_command(  # type: ignore[attr-defined]
        {
            vol.Required("type"): f"{DOMAIN}/get_marks",
            vol.Required("config_entry_id"): str,
            vol.Optional("child_key"): str,
            vol.Optional("limit", default=50): int,
        }
    )
    @websocket_api.async_response  # type: ignore[attr-defined]
    async def ws_get_marks(hass_, connection, msg):  # noqa: ANN001
        ceid = msg["config_entry_id"]
        limit = msg.get("limit", 50)
        child_key = msg.get("child_key")
        data = hass.data[DOMAIN][ceid]["marks"].select_marks(child_key, limit)
        connection.send_result(msg["id"], {"items": data})

    websocket_api.async_register_command(hass, ws_get_marks)

    @websocket_api.websocket_command(  # type: ignore[attr-defined]
        {
            vol.Required("type"): f"{DOMAIN}/get_messages",
            vol.Required("config_entry_id"): str,
            vol.Optional("child_key"): str,
            vol.Optional("limit", default=50): int,
        }
    )
    @websocket_api.async_response  # type: ignore[attr-defined]
    async def ws_get_messages(hass_, connection, msg):  # noqa: ANN001
        ceid = msg["config_entry_id"]
        limit = msg.get("limit", 50)
        child_key = msg.get("child_key")
        data = hass.data[DOMAIN][ceid]["messages"].select_messages(child_key, limit)
        connection.send_result(msg["id"], {"items": data})

    websocket_api.async_register_command(hass, ws_get_messages)

    @websocket_api.websocket_command(  # type: ignore[attr-defined]
        {
            vol.Required("type"): f"{DOMAIN}/get_timetable",
            vol.Required("config_entry_id"): str,
            vol.Optional("child_key"): str,
            vol.Optional("limit", default=3): int,
        }
    )
    @websocket_api.async_response  # type: ignore[attr-defined]
    async def ws_get_timetable(hass_, connection, msg):  # noqa: ANN001
        ceid = msg["config_entry_id"]
        limit = msg.get("limit", 3)
        child_key = msg.get("child_key")
        data = hass.data[DOMAIN][ceid]["timetable"].select_timetable(child_key, limit)
        connection.send_result(msg["id"], {"items": data})

    websocket_api.async_register_command(hass, ws_get_timetable)

    @websocket_api.websocket_command(  # type: ignore[attr-defined]
        {
            vol.Required("type"): f"{DOMAIN}/get_absence",
            vol.Required("config_entry_id"): str,
            vol.Optional("child_key"): str,
        }
    )
    @websocket_api.async_response  # type: ignore[attr-defined]
    async def ws_get_absence(hass_, connection, msg):  # noqa: ANN001
        ceid = msg["config_entry_id"]
        child_key = msg.get("child_key")
        data = hass.data[DOMAIN][ceid]["absence"].select_absence(child_key)
        connection.send_result(msg["id"], {"absence": data})

    websocket_api.async_register_command(hass, ws_get_absence)


@callback
def _async_update_multiple_entries_issue(hass: HomeAssistant) -> None:
    """Raise a repair issue while more than one config entry exists.

    The integration is one hub holding every child and school, so a second
    entry is a misconfiguration: the ``bakalari.*`` services are domain-wide
    and act on one entry only.
    """
    entries = hass.config_entries.async_entries(
        DOMAIN, include_ignore=False, include_disabled=False
    )
    if len(entries) > 1:
        ir.async_create_issue(
            hass,
            DOMAIN,
            ISSUE_MULTIPLE_CONFIG_ENTRIES,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_MULTIPLE_CONFIG_ENTRIES,
            translation_placeholders={"count": str(len(entries))},
            learn_more_url="https://github.com/schizza/bakalari-ha#jedna-polo%C5%BEka-integrace",
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, ISSUE_MULTIPLE_CONFIG_ENTRIES)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up of Bakalari component."""

    _async_update_multiple_entries_issue(hass)

    children: ChildrenIndex = ChildrenIndex.from_entry(entry)

    # create shared library for each child
    _clients: dict[str, BakalariClient] = {}
    for child in children.children:
        _LOGGER.debug(
            "[class=%s module=%s] Creating client for child: %s",
            object.__name__,
            __name__,
            child.display_name,
        )

        _client = BakalariClient(
            hass, entry, children.option_key_for_child(child.key) or ""
        )
        _clients[child.key] = _client

    coord_marks = BakalariMarksCoordinator(hass, entry, children, _clients)
    coord_msgs = BakalariMessagesCoordinator(hass, entry, children, _clients)
    coord_tt = BakalariTimetableCoordinator(hass, entry, children, _clients)
    coord_noticeboard: BakalariNoticeboardCoordinator = BakalariNoticeboardCoordinator(
        hass, entry, children, _clients
    )
    coord_absence = BakalariAbsenceCoordinator(hass, entry, children, _clients)
    coord_homeworks = BakalariHomeworksCoordinator(hass, entry, children, _clients)
    coord_events = BakalariEventsCoordinator(hass, entry, children, _clients)

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {
        "children": children,
        "clients": _clients,
        "marks": coord_marks,
        "messages": coord_msgs,
        "timetable": coord_tt,
        "noticeboard": coord_noticeboard,
        "absence": coord_absence,
        "homeworks": coord_homeworks,
        "events": coord_events,
    }

    # The first refresh may report messages and automations react with an action
    _register_services(hass)

    # Do the first refresh in parallel
    await asyncio.gather(
        coord_marks.async_config_entry_first_refresh(),
        coord_tt.async_config_entry_first_refresh(),
        coord_absence.async_config_entry_first_refresh(),
        # These report a failed fetch, which must not block setup of the others
        coord_msgs.async_refresh(),
        coord_noticeboard.async_refresh(),
        coord_homeworks.async_refresh(),
        coord_events.async_refresh(),
    )

    # Device Registry
    _register_devices(hass, entry, children)

    _register_websocket(hass, entry)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    if hass.state is not CoreState.running:
        # Messages that arrived while Home Assistant was down are reported now,
        # when automations can hear about them.
        async def _check_messages(_hass: HomeAssistant) -> None:
            await coord_msgs.async_refresh()
            await coord_noticeboard.async_refresh()

        entry.async_on_unload(async_at_started(hass, _check_messages))
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Move tokens out of options while retaining child configuration."""
    if entry.version > 2:
        return False
    if entry.version == 1:
        children = ensure_children_dict(entry.options.get(CONF_CHILDREN, {}))
        credentials = {}
        for child_id, child in children.items():
            credentials[child_id] = {
                CONF_ACCESS_TOKEN: child.pop(CONF_ACCESS_TOKEN, ""),
                CONF_REFRESH_TOKEN: child.pop(CONF_REFRESH_TOKEN, ""),
            }
        hass.config_entries.async_update_entry(
            entry,
            data={**entry.data, CONF_CREDENTIALS: credentials},
            options={**entry.options, CONF_CHILDREN: children},
            version=2,
        )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""

    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
        _unregister_services(hass)
    _async_update_multiple_entries_issue(hass)
    return ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Forget the reported messages and re-evaluate the repair issue."""
    for coordinator in (BakalariMessagesCoordinator, BakalariNoticeboardCoordinator):
        await SeenMessages(hass, entry.entry_id, coordinator.kind).async_remove()
    await class_store(hass, entry.entry_id).async_remove()
    _async_update_multiple_entries_issue(hass)
