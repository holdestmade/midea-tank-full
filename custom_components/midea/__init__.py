"""The Midea integration (custom override with the A1 tank sensors restored).

CUSTOM: this is the Home Assistant 2026.12.1 core ``midea`` integration, run as a
custom integration on Home Assistant 2026.12.2 or later. midea-local 15.5.0
(shipped with 2026.12.2) disables the tank level and tank full attributes for
the A1 dehumidifier model 00000Q1C. This override puts them back. Every change
from the core code is marked with a ``CUSTOM:`` comment.
"""

from collections.abc import Mapping
from functools import partial
from typing import Any

from awesomeversion import AwesomeVersion  # CUSTOM: for the minimum version check
from midealocal.const import ProtocolVersion
from midealocal.device import MideaDevice
from midealocal.devices import device_selector
from midealocal.devices.a1 import (  # CUSTOM: needed to restore the tank sensors
    DeviceAttributes as A1Attributes,
    MideaA1Device,
)
from midealocal.discover import discover

from homeassistant.const import (
    CONF_DEVICE_ID,
    CONF_IP_ADDRESS,
    CONF_MAC,
    CONF_MODEL,
    CONF_NAME,
    CONF_PORT,
    CONF_PROTOCOL,
    CONF_TOKEN,
    CONF_TYPE,
    EVENT_HOMEASSISTANT_STOP,
    Platform,
    __version__ as HA_VERSION,  # CUSTOM: for the minimum version check
)
from homeassistant.core import Event, HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.typing import ConfigType  # CUSTOM: for async_setup

from .const import CONF_KEY, CONF_SN, CONF_SUBTYPE, DOMAIN, LOGGER
from .entity import MideaConfigEntry
from .utils import async_remove_unsupported_entities

_PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CLIMATE,
    Platform.FAN,
    Platform.HUMIDIFIER,
    Platform.LIGHT,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TIME,
    Platform.WATER_HEATER,
]

# CUSTOM: async_setup below needs a config schema; this integration is set up
# from the UI only, as in core.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# CUSTOM: the oldest Home Assistant release this override runs on. Older
# releases still ship midea-local 15.4.0, which has the tank sensors, so the
# core integration should be used there instead.
MIN_HA_VERSION = AwesomeVersion("2026.12.2")


def _subtype_int(value: object, default: int = 0) -> int:
    """Coerce a cloud model number into the integer subtype midealocal expects."""
    if isinstance(value, (int, str)):
        try:
            return int(value)
        except ValueError:
            return default
    return default


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """CUSTOM: refuse to load on Home Assistant releases older than 2026.12.2."""
    if AwesomeVersion(HA_VERSION) < MIN_HA_VERSION:
        LOGGER.error(
            "This custom Midea integration needs Home Assistant %s or later "
            "(running %s); remove custom_components/midea to use the built-in "
            "integration, which still has the tank sensors on this release",
            MIN_HA_VERSION,
            HA_VERSION,
        )
        return False
    return True


def _restore_a1_tank_attributes(device: MideaDevice) -> None:
    """CUSTOM: undo midea-local's per-model removal of the A1 tank attributes.

    midea-local 15.5.0 sets ``_tank_level`` to False for some models (00000Q1C)
    and deletes the ``tank`` and ``tank_full`` attributes, so no entities are
    created for them and ``tank_full`` is never recalculated. Turning the flag
    back on and adding the attributes with the library's own defaults restores
    the 15.4.0 behaviour (Home Assistant 2026.12.1) for that device only.
    """
    if not isinstance(device, MideaA1Device):
        return
    if getattr(device, "_tank_level", True) and A1Attributes.tank_full in (
        device.attributes
    ):
        return  # Not affected: the library already reports the tank sensors.
    if not hasattr(device, "_tank_level"):
        # A future midea-local release has changed how it hides these
        # attributes; do nothing rather than guess at its internals.
        LOGGER.warning(
            "Device %s (model %s): cannot restore the tank sensors with this "
            "midea-local version",
            device.device_id,
            device.model,
        )
        return
    LOGGER.debug(
        "Device %s (model %s): restoring the tank level and tank full sensors",
        device.device_id,
        device.model,
    )
    device._tank_level = True  # noqa: SLF001  # pylint: disable=protected-access
    attributes = device._attributes  # noqa: SLF001  # pylint: disable=protected-access
    attributes.setdefault(A1Attributes.tank, 0)
    attributes.setdefault(A1Attributes.tank_full, None)


def _create_device(data: Mapping[str, Any], ip_address: str) -> MideaDevice | None:
    """Create the device object for the given entry data and IP address."""
    # CUSTOM: keep the device so the tank attributes can be restored below.
    device = device_selector(
        data[CONF_NAME],
        data[CONF_DEVICE_ID],
        data[CONF_TYPE],
        ip_address,
        data[CONF_PORT],
        data[CONF_TOKEN],
        data[CONF_KEY],
        ProtocolVersion(data[CONF_PROTOCOL]),
        data[CONF_MODEL],
        _subtype_int(data[CONF_SUBTYPE]),
        data.get(CONF_MAC, None),
        data.get(CONF_SN, None),
    )
    # CUSTOM: restore the A1 tank sensors removed in midea-local 15.5.0.
    if device is not None:
        _restore_a1_tank_attributes(device)
    return device


async def _async_discover_current_ip(device_id: int) -> str | None:
    """Look up the device's current IP address via local discovery.

    Devices reply to the discovery broadcast with a persistent device_id
    regardless of their current IP, so this can find a device that has
    moved to a new DHCP-assigned address.
    """
    found = await discover()
    device = found.get(device_id)
    return device[CONF_IP_ADDRESS] if device else None


async def async_setup_entry(hass: HomeAssistant, entry: MideaConfigEntry) -> None:
    """Set up Midea from a config entry."""

    data: Mapping[str, Any] = entry.data
    device_id: int = data[CONF_DEVICE_ID]
    ip_address: str = data[CONF_IP_ADDRESS]

    device = _create_device(data, ip_address)
    if device is None:
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="unable_initialize_device"
        )

    connected = await device.connect(check_protocol=True)
    if not connected:
        new_ip_address = await _async_discover_current_ip(device_id)
        if new_ip_address and new_ip_address != ip_address:
            LOGGER.debug(
                "Device %s moved from %s to %s, updating config entry",
                device_id,
                ip_address,
                new_ip_address,
            )
            data = {**data, CONF_IP_ADDRESS: new_ip_address}
            hass.config_entries.async_update_entry(entry, data=data)
            new_device = _create_device(data, new_ip_address)
            if new_device is not None:
                device = new_device
                connected = await device.connect(check_protocol=True)
        if not connected:
            raise ConfigEntryNotReady(
                translation_domain=DOMAIN,
                translation_key="unable_connect_device",
                translation_placeholders={"device_id": str(device_id)},
            )

    unavailable_logged = False

    def _log_availability(_status: Mapping[str, Any]) -> None:
        """Log once when the device goes offline and once when it is back."""
        nonlocal unavailable_logged
        if not device.available and not unavailable_logged:
            LOGGER.info("Device %s is unavailable", device_id)
            unavailable_logged = True
        elif device.available and unavailable_logged:
            LOGGER.info("Device %s is back online", device_id)
            unavailable_logged = False

    device.register_update(_log_availability)
    entry.async_on_unload(partial(device.unregister_update, _log_availability))

    async_remove_unsupported_entities(hass, device)

    await device.open()
    entry.runtime_data = device
    entry.async_on_unload(device.close)

    async def _async_close(_event: Event) -> None:
        await device.close()

    # Config entries are not unloaded at shutdown, so close the device here
    # before the supervisor task is cancelled from under it.
    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _async_close)
    )
    await hass.config_entries.async_forward_entry_setups(entry, _PLATFORMS)


async def async_migrate_entry(hass: HomeAssistant, entry: MideaConfigEntry) -> None:
    """Migrate an old config entry."""
    if entry.minor_version < 2:
        # minor_version 2 adds mac/serial number; discovery already parses both
        # from the device reply, so backfill them for pre-existing entries.
        discovered = await discover(ip_address=entry.data[CONF_IP_ADDRESS])
        device = discovered.get(entry.data[CONF_DEVICE_ID], {})
        new_data = {**entry.data}
        if mac := device.get(CONF_MAC):
            new_data[CONF_MAC] = mac
        if serial_number := device.get(CONF_SN):
            new_data[CONF_SN] = serial_number

        # Drop any network-mac connection with an empty value so only a real
        # address remains; the device registry never removes these on its own.
        device_registry = dr.async_get(hass)
        for device_entry in dr.async_entries_for_config_entry(
            device_registry, entry.entry_id
        ):
            connections = {
                connection
                for connection in device_entry.connections
                if connection[0] != dr.CONNECTION_NETWORK_MAC
                or str(connection[1]).lower() not in ("", "none")
            }
            if connections != device_entry.connections:
                device_registry.async_update_device(
                    device_entry.id, new_connections=connections
                )

        hass.config_entries.async_update_entry(entry, data=new_data, minor_version=2)


async def async_unload_entry(hass: HomeAssistant, entry: MideaConfigEntry) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, _PLATFORMS)
