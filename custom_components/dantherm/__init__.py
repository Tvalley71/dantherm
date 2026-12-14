"""Dantherm Integration."""

import logging
from typing import Any, Final

import homeassistant.helpers.config_validation as cv
import homeassistant.helpers.device_registry as dr
import homeassistant.helpers.entity_registry as er
import pymodbus
import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_HOST,
    CONF_NAME,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    EVENT_HOMEASSISTANT_STARTED,
    Platform,
    __version__,
)
from homeassistant.core import CoreState, Event, HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.storage import Store
from homeassistant.helpers.translation import async_get_translations
from packaging import version

from .const import DEFAULT_NAME, DEFAULT_SCAN_INTERVAL, DOMAIN
from .device import DanthermDevice
from .device_map import (
    ATTR_CALENDAR,
    ATTR_FIREPLACE_MODE,
    ATTR_SENSOR_FILTERING,
    CONF_BOOST_MODE_TRIGGER,
    CONF_DISABLE_NOTIFICATIONS,
    CONF_DISABLE_TEMPERATURE_UNKNOWN,
    CONF_ECO_MODE_TRIGGER,
    CONF_ENABLE_SENSOR_FILTERING,
    CONF_HOME_MODE_TRIGGER,
    REQUIRED_PYMODBUS_VERSION,
)
from .discovery import async_discover
from .helpers import get_primary_entry_id, is_primary_entry
from .notifications import async_create_exception_notification
from .services import async_setup_services
from .store import DanthermStore

# Constants only for migration use
ATTR_DISABLE_ALARM_NOTIFICATIONS: Final = "disable_alarm_notifications"
# Number of setup attempts before discovery is triggered. Discovery will only run once with
# each startup of Home Assistant.
DISCOVERY_TRIGGER_ATTEMPT: Final = 4
ATTR_SETUP_ATTEMPTS: Final = "setup_attempts"


_LOGGER = logging.getLogger(__name__)

DANTHERM_MODBUS_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): cv.string,
        vol.Required(CONF_HOST): cv.string,
        vol.Required(CONF_PORT): cv.string,
        vol.Optional(
            CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL
        ): cv.positive_int,
    }
)

CONFIG_SCHEMA = vol.Schema(
    {DOMAIN: vol.Schema({cv.slug: DANTHERM_MODBUS_SCHEMA})}, extra=vol.ALLOW_EXTRA
)

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CALENDAR,
    Platform.CLIMATE,
    Platform.COVER,
    Platform.EVENT,
    Platform.FAN,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TEXT,
]

DEFAULT_OPTIONS = {
    CONF_HOME_MODE_TRIGGER: "",
    CONF_BOOST_MODE_TRIGGER: "",
    CONF_ECO_MODE_TRIGGER: "",
    CONF_DISABLE_TEMPERATURE_UNKNOWN: False,
    CONF_DISABLE_NOTIFICATIONS: False,
    CONF_ENABLE_SENSOR_FILTERING: False,
}


async def _migrate_sensor_filtering_option(
    hass: HomeAssistant, entry: ConfigEntry, options: dict[str, Any]
) -> tuple[dict[str, Any], bool]:
    """Transfer the legacy switch state to the new checkbox option."""

    entity_store = DanthermStore(hass, entry.data.get(CONF_NAME))
    await entity_store.async_load_entities()
    legacy_value = entity_store.get_stored_entity_state(ATTR_SENSOR_FILTERING)
    if legacy_value is not None:
        if isinstance(legacy_value, bool):
            pass
        elif isinstance(legacy_value, str):
            normalized = legacy_value.strip().lower()
            if normalized in {"on", "true", "1"}:
                legacy_value = True
            elif normalized in {"off", "false", "0"}:
                legacy_value = False
            else:
                legacy_value = None
        else:
            _LOGGER.warning(
                "Unexpected legacy value type for sensor filtering: %s (%s)",
                legacy_value,
                type(legacy_value),
            )
            legacy_value = None

    if legacy_value is not None:
        options[CONF_ENABLE_SENSOR_FILTERING] = legacy_value
        return options, True

    options[CONF_ENABLE_SENSOR_FILTERING] = False
    return options, True


async def _remove_legacy_sensor_filtering_entity(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Remove the old sensor-filtering switch entity from the registry."""
    entity_registry = er.async_get(hass)
    entity_id = entity_registry.async_get_entity_id(
        "switch",
        DOMAIN,
        f"{entry.entry_id}_{ATTR_SENSOR_FILTERING}",
    )
    if entity_id:
        entity_registry.async_remove(entity_id)


async def _remove_unsupported_fireplace_entity(
    hass: HomeAssistant, entry: ConfigEntry, device: DanthermDevice
) -> None:
    """Remove a stale fireplace switch when the device does not support it."""
    if not await device.async_get_fireplace_mode_exclude():
        return

    entity_registry = er.async_get(hass)
    stale_entries = [
        registry_entry
        for registry_entry in entity_registry.entities.values()
        if registry_entry.config_entry_id == entry.entry_id
        and registry_entry.platform == DOMAIN
        and registry_entry.domain == Platform.SWITCH
        and (
            registry_entry.translation_key == ATTR_FIREPLACE_MODE
            or registry_entry.unique_id == f"{entry.entry_id}_{ATTR_FIREPLACE_MODE}"
        )
    ]
    for registry_entry in stale_entries:
        entity_registry.async_remove(registry_entry.entity_id)
        _LOGGER.info(
            "Removed stale fireplace entity %s for unsupported device",
            registry_entry.entity_id,
        )


def get_expected_serial_for_entry(
    hass: HomeAssistant, entry: ConfigEntry
) -> str | None:
    """Get the expected serial number for a config entry."""
    dev_reg = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(dev_reg, entry.entry_id)
    # Only 1 device is expected
    for dev in devices:
        if dev.serial_number is not None:
            return dev.serial_number
    return None


async def _migrate_entities_unique_ids(
    hass: HomeAssistant, config_entry: ConfigEntry
) -> bool:
    """Migrate entity unique IDs from device_name format to config_entry format."""
    ent_reg = er.async_get(hass)

    # Get device info for migration context
    device_registry = dr.async_get(hass)
    devices = dr.async_entries_for_config_entry(device_registry, config_entry.entry_id)

    if not devices:
        _LOGGER.warning("🔄 MIGRATION: No devices found for config entry")
        return False

    device = devices[0]  # Should only be one device
    device_name = config_entry.data.get(CONF_NAME, "Dantherm").replace(" ", "_").lower()

    _LOGGER.warning(
        "🔄 MIGRATION: Starting entity migration for device %s (name: %s)",
        device.id,
        device_name,
    )

    # Find ALL entities for this config entry
    all_entities = [
        entry
        for entry in ent_reg.entities.values()
        if entry.config_entry_id == config_entry.entry_id and entry.platform == DOMAIN
    ]

    _LOGGER.warning(
        "🔄 MIGRATION: Found %d entities to check for migration", len(all_entities)
    )

    # Log existing entities BEFORE migration
    for entry in all_entities:
        _LOGGER.warning(
            "BEFORE MIGRATION: %s → unique_id: %s", entry.entity_id, entry.unique_id
        )

    changed = False

    def migrate_entity_callback(
        entry_to_migrate: er.RegistryEntry,
    ) -> dict[str, Any] | None:
        nonlocal changed

        uid = entry_to_migrate.unique_id
        if not uid:
            return None

        # Strategy: Use translation_key for language-independent migration
        translation_key = entry_to_migrate.translation_key

        if not translation_key:
            _LOGGER.warning(
                "Entity %s has no translation_key - this should not happen in modern integrations",
                entry_to_migrate.entity_id,
            )
            return None

        # Build new unique_id using config_entry_id + translation_key
        new_uid = f"{config_entry.entry_id}_{translation_key}"

        # Only migrate if unique_id actually needs to change
        if new_uid == uid:
            _LOGGER.debug(
                "SKIP: Entity %s already has correct unique_id format: %s",
                entry_to_migrate.entity_id,
                uid,
            )
            return None

        # Check for conflicts BEFORE migration
        conflict_entity_id = ent_reg.async_get_entity_id(
            entry_to_migrate.domain, DOMAIN, new_uid
        )
        if conflict_entity_id and conflict_entity_id != entry_to_migrate.entity_id:
            _LOGGER.warning(
                "CONFLICT: Target unique_id %s already exists for entity %s (current entity: %s)",
                new_uid,
                conflict_entity_id,
                entry_to_migrate.entity_id,
            )
            return None

        _LOGGER.warning(
            "✅ MIGRATE: %s unique_id %s → %s (translation_key: %s)",
            entry_to_migrate.entity_id,
            uid,
            new_uid,
            translation_key,
        )
        changed = True
        return {"new_unique_id": new_uid}

    # Perform migration for all matching entities
    for entry_to_migrate in all_entities:
        migration_result = migrate_entity_callback(entry_to_migrate)
        if migration_result and "new_unique_id" in migration_result:
            # Use the official API to update the unique_id
            ent_reg.async_update_entity(
                entry_to_migrate.entity_id,
                new_unique_id=migration_result["new_unique_id"],
            )

    if changed:
        _LOGGER.warning(
            "🔄 MIGRATION: Entity unique_id migration completed successfully"
        )

        # Log entities AFTER migration
        updated_entities = [
            entry
            for entry in ent_reg.entities.values()
            if entry.config_entry_id == config_entry.entry_id
            and entry.platform == DOMAIN
        ]
        for entry in updated_entities:
            _LOGGER.warning(
                "AFTER MIGRATION: %s → unique_id: %s", entry.entity_id, entry.unique_id
            )
    else:
        _LOGGER.warning("🔄 MIGRATION: No entities needed migration")

    return changed


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Set up the Dantherm component."""

    hass.data[DOMAIN] = {}
    await async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Dantherm from a config entry."""

    _LOGGER.debug(
        "🏁 SETUP DEBUG: entry title = %s, entry id = %s, entry version = %s, HA version = %s, PyModbus version = %s",
        entry.title,
        entry.entry_id,
        entry.version,
        __version__,
        pymodbus.__version__,
    )

    if version.parse(pymodbus.__version__) < version.parse(REQUIRED_PYMODBUS_VERSION):
        translations = await async_get_translations(
            hass, hass.config.language, "dantherm"
        )
        message_template = translations.get("exceptions.pymodbus_version")

        if not message_template:
            message_template = "This integration requires pymodbus version %s or newer, but %s is installed"

        raise RuntimeError(
            message_template % (REQUIRED_PYMODBUS_VERSION, pymodbus.__version__)
        )

    options = dict(entry.options)
    if not options:
        _LOGGER.warning("No stored options found, initializing defaults")
        options = dict(DEFAULT_OPTIONS)

    await _remove_legacy_sensor_filtering_entity(hass, entry)

    _LOGGER.debug("Loading stored options in setup: %s", options)

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN].setdefault(entry.entry_id, {})

    # Get the entry data
    entry_data = hass.data[DOMAIN][entry.entry_id]
    # Set the default number of setup attempts to 0 if not already set
    entry_data.setdefault(ATTR_SETUP_ATTEMPTS, 0)

    name = entry.data[CONF_NAME]
    host = entry.data[CONF_HOST]
    port = entry.data[CONF_PORT]

    # Migration: Handle old scan_interval values for existing users
    scan_interval = entry.data[CONF_SCAN_INTERVAL]
    _LOGGER.debug("Current scan_interval: %s", scan_interval)

    # Ensure scan_interval is reasonable (between 5 and 300 seconds)
    if scan_interval < 5:
        _LOGGER.warning("Scan interval %s too low, setting to 5 seconds", scan_interval)
        scan_interval = 5
    elif scan_interval > 300:
        _LOGGER.warning(
            "Scan interval %s too high, setting to 300 seconds", scan_interval
        )
        scan_interval = 300

    _LOGGER.debug("Setup %s.%s", DOMAIN, name)

    # Try to connect to the device at the configured address
    device = DanthermDevice(hass, name, host, port, 1, scan_interval, entry)
    try:
        coordinator = await device.async_init_and_connect()
        if coordinator is None:
            raise ConfigEntryNotReady("Failed to create coordinator")
    except ValueError as ex:
        if entry_data[ATTR_SETUP_ATTEMPTS] <= DISCOVERY_TRIGGER_ATTEMPT:
            entry_data[ATTR_SETUP_ATTEMPTS] += 1
        if entry_data[ATTR_SETUP_ATTEMPTS] == DISCOVERY_TRIGGER_ATTEMPT:
            _LOGGER.warning(
                "Could not connect to device at %s, starting discovery", host
            )
            # Only run discovery at startup, not on later disconnects
            discovered = await async_discover(hass, host)
            found = False
            for d in discovered:
                ip = d["ip"]

                expected_serial = get_expected_serial_for_entry(hass, entry)
                if not expected_serial:
                    _LOGGER.warning(
                        "No serial number found for device registry entry: %s",
                        entry.entry_id,
                    )
                    continue

                _LOGGER.debug("Serial from device registry: %s", expected_serial)

                test_device = DanthermDevice(
                    hass, name, ip, port, 1, scan_interval, entry
                )
                candidate_coordinator = None
                selected_device = False

                try:
                    candidate_coordinator = await test_device.async_init_and_connect()
                    if candidate_coordinator is None:
                        _LOGGER.warning(
                            "Failed to create coordinator for device at %s", ip
                        )
                        continue

                    # Match serial number read from the test device with the expected
                    # serial number from config entry
                    serial = test_device.get_device_serial_number
                    if str(serial) == expected_serial:
                        _LOGGER.info("Found device at new IP %s", ip)
                        # Update config entry with new IP
                        new_data = dict(entry.data)
                        new_data[CONF_HOST] = ip
                        hass.config_entries.async_update_entry(entry, data=new_data)
                        device = test_device
                        coordinator = candidate_coordinator
                        found = True
                        selected_device = True

                        # Send a notification about the rediscovery
                        if not options.get(CONF_DISABLE_NOTIFICATIONS, False):
                            await async_create_exception_notification(
                                hass,
                                name,
                                "rediscovery",
                                domain=DOMAIN.capitalize(),
                                serial_number=str(serial),
                                ip_address=ip,
                            )
                        break
                except Exception:  # noqa: BLE001
                    continue
                finally:
                    if not selected_device:
                        cleanup_coordinator = (
                            candidate_coordinator or test_device.coordinator
                        )
                        if cleanup_coordinator is not None:
                            await cleanup_coordinator.async_shutdown()
                        await test_device.disconnect_and_close()
            if not found:
                raise ConfigEntryNotReady("Device not found on network") from ex
        else:
            raise ConfigEntryNotReady(f"Timeout while connecting {host}") from ex

    hass.data[DOMAIN][entry.entry_id] = {
        "device": device,
        "coordinator": coordinator,
        CONF_BOOST_MODE_TRIGGER: options.get(CONF_BOOST_MODE_TRIGGER, ""),
        CONF_ECO_MODE_TRIGGER: options.get(CONF_ECO_MODE_TRIGGER, ""),
        CONF_HOME_MODE_TRIGGER: options.get(CONF_HOME_MODE_TRIGGER, ""),
        CONF_DISABLE_TEMPERATURE_UNKNOWN: options.get(
            CONF_DISABLE_TEMPERATURE_UNKNOWN, False
        ),
        CONF_DISABLE_NOTIFICATIONS: options.get(CONF_DISABLE_NOTIFICATIONS, False),
        CONF_ENABLE_SENSOR_FILTERING: options.get(CONF_ENABLE_SENSOR_FILTERING, False),
    }

    # MIGRATION: Fireplace support is only known after connecting to the device.
    await _remove_unsupported_fireplace_entity(hass, entry, device)

    # Forward setup to platforms
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    try:
        await device.async_start()
    except Exception:
        _LOGGER.exception("Failed to start device")
        await coordinator.async_shutdown()
        await device.disconnect_and_close()
        hass.data[DOMAIN].pop(entry.entry_id, None)
        return False

    async def _init_after_start(event: Event | None = None) -> None:
        """Initialize the device after Home Assistant has started."""
        hass.async_create_task(device.async_init_after_start())

    # Initialize immediately after reload, otherwise wait for Home Assistant startup.
    if hass.state == CoreState.running:
        await _init_after_start()
    else:
        # Listen for the Home Assistant started event to run the routine
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _init_after_start)

    return True


async def async_migrate_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    """Migrate old entry."""

    _LOGGER.info("Migrating config entry from version %s", config_entry.version)
    options = dict(config_entry.options)
    data = dict(config_entry.data)
    from_version = config_entry.version

    # Version 1: Move disable_alarm_notifications to disable_notifications
    if config_entry.version == 1:
        if (
            CONF_DISABLE_NOTIFICATIONS not in options
            and ATTR_DISABLE_ALARM_NOTIFICATIONS in options
        ):
            options[CONF_DISABLE_NOTIFICATIONS] = options.pop(
                ATTR_DISABLE_ALARM_NOTIFICATIONS
            )
        hass.config_entries.async_update_entry(config_entry, options=options, version=2)
        _LOGGER.info(
            "Upgrading config entry from version %s to 2 (disable_alarm_notifications to disable_notifications migration)",
            from_version,
        )

    # Version 2: Enhanced unique_id migration logic
    if config_entry.version == 2:
        # Perform entity unique_id migration here in migration function
        await _migrate_entities_unique_ids(hass, config_entry)

        # Clean up deprecated uids_migrated flag (no longer needed with version-based migration)
        if "uids_migrated" in data:
            data.pop("uids_migrated")
            _LOGGER.debug(
                "Removed deprecated uids_migrated flag from config entry data"
            )

        hass.config_entries.async_update_entry(config_entry, version=3)
        _LOGGER.info(
            "Upgrading config entry from version %s to 3 (enhanced unique_id migration)",
            from_version,
        )

    # Version 3: Migrate legacy sensor filtering switch state to options checkbox
    if config_entry.version == 3:
        options, changed = await _migrate_sensor_filtering_option(
            hass, config_entry, options
        )
        hass.config_entries.async_update_entry(
            config_entry,
            options=options if changed else config_entry.options,
            version=4,
        )
        _LOGGER.info(
            "Upgrading config entry from version %s to 4 (sensor_filtering checkbox migration)",
            from_version,
        )

    # Version 4: Stale fireplace entities are removed after device capabilities load
    if config_entry.version == 4:
        hass.config_entries.async_update_entry(config_entry, version=5)
        _LOGGER.info(
            "Upgrading config entry from version %s to 5 (fireplace capability migration)",
            from_version,
        )

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    # Check if this entry was primary before unload
    was_primary = is_primary_entry(hass, entry.entry_id)
    entry_data = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})

    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator = entry_data.get("coordinator")
        if coordinator is not None:
            await coordinator.async_shutdown()
        hass.data[DOMAIN].pop(entry.entry_id, None)

        # Promote and reload new primary, so it can create shared calendar
        if was_primary:
            new_primary = get_primary_entry_id(hass)
            if new_primary and new_primary != entry.entry_id:
                hass.async_create_task(hass.config_entries.async_reload(new_primary))

    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Clean up persistent data when a config entry is removed."""
    # Remove per-instance calendar storage
    await Store(hass, 1, f"{DOMAIN}_calendar_{entry.entry_id}").async_remove()

    # Clear any runtime references (entity removal already runs, but be safe)
    domain_data = hass.data.get(DOMAIN, {})
    if isinstance(domain_data, dict):
        entry_data = domain_data.get(entry.entry_id)
        if isinstance(entry_data, dict):
            entry_data.pop(ATTR_CALENDAR, None)
        # If this entry owned the global calendar pointer, drop it
        if domain_data.get(ATTR_CALENDAR) is not None:
            try:
                owner_id = getattr(domain_data[ATTR_CALENDAR], "_config_entry_id", None)
            except (AttributeError, TypeError):  # fmt: skip
                owner_id = None
            if owner_id == entry.entry_id:
                domain_data.pop(ATTR_CALENDAR, None)
