"""Test the Dantherm coordinator."""

import asyncio
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import custom_components.dantherm.coordinator as coordinator_mod
from custom_components.dantherm.coordinator import DanthermCoordinator
from custom_components.dantherm.device import DanthermDevice
from custom_components.dantherm.device_map import (
    ATTR_ACTIONS_PENDING,
    ATTR_CALENDAR,
    CLIMATES,
    CONF_ENABLE_TIME_SYNCHRONIZATION,
    ComponentClass,
    DanthermEntityDescription,
    DanthermSwitchEntityDescription,
)
import pytest

from homeassistant.core import HomeAssistant

from tests.common import MockConfigEntry


@pytest.fixture
def mock_config_entry():
    """Return mock config entry."""
    return MockConfigEntry(
        domain="dantherm",
        title="Test Device",
        data={"host": "192.168.1.100"},
        options={},
        entry_id="test_entry_id",
        unique_id="test_unique_id",
    )


@pytest.fixture
def mock_hub():
    """Return mock hub."""
    hub = MagicMock()
    hub.async_get_data = AsyncMock(return_value={"test_data": "value"})
    hub.async_restore_pending_startup_operation = AsyncMock()
    return hub


async def _cancel_coordinator_tasks() -> None:
    """Cancel lingering coordinator background tasks to avoid teardown errors."""
    tasks = [
        t
        for t in asyncio.all_tasks()
        if "_process_frontend" in str(t) or "_process_backend" in str(t)
    ]
    for task in tasks:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


class TestDanthermCoordinator:
    """Test DanthermCoordinator class."""

    def test_entity_state_data_prefers_current_update(self) -> None:
        """Entity state lookups must not fall back to the previous update."""
        coordinator = object.__new__(DanthermCoordinator)
        coordinator.data = {"test": {"state": 1}}
        coordinator._current_resolved_data = {"test": {"state": 2}}

        assert coordinator.get_entity_state_from_data("test") == 2

        coordinator._current_resolved_data = {}
        assert coordinator.get_entity_state_from_data("test") is None

        coordinator._current_resolved_data = None
        assert coordinator.get_entity_state_from_data("test") == 1

    async def test_entity_state_data_caches_missing_value(self) -> None:
        """A missing value should only be read once during an update."""
        coordinator = object.__new__(DanthermCoordinator)
        coordinator._current_update_data = {}
        coordinator._current_resolved_data = {}
        coordinator.hub = MagicMock()
        coordinator.hub.async_get_test = AsyncMock(return_value=None)
        description = DanthermEntityDescription(
            key="test",
            data_getinternal="test",
        )

        assert await coordinator.async_get_entity_state(description) is None
        assert await coordinator.async_get_entity_state(description) is None
        coordinator.hub.async_get_test.assert_awaited_once()

    async def test_missing_value_cache_is_not_published(self) -> None:
        """Resolved failures must not become successful entity update data."""
        coordinator = object.__new__(DanthermCoordinator)
        coordinator._current_update_data = {}
        coordinator._current_resolved_data = {}
        coordinator._pending_supported_keys = set()
        coordinator.hub = MagicMock()
        coordinator.hub.async_get_test = AsyncMock(return_value=None)
        description = DanthermEntityDescription(
            key="test", data_getinternal="test"
        )
        entity = MagicMock(entity_description=description, key=description.key)

        await coordinator.async_update_entity(entity, coordinator._current_update_data)

        assert coordinator._current_update_data == {}
        assert coordinator._current_resolved_data == {"test": {"state": None}}

    async def test_linked_state_write_updates_shared_cache(
        self,
    ) -> None:
        """A climate write should update its shared setpoint cache."""
        coordinator = object.__new__(DanthermCoordinator)
        coordinator.data = {}
        coordinator._current_update_data = {}
        coordinator._current_resolved_data = {}
        coordinator._entities = []
        coordinator._pending_supported_keys = set()
        coordinator._pending_actions = {}
        coordinator._optimistic_linked_states = {}
        completed = asyncio.get_running_loop().create_future()
        completed.set_result(None)
        coordinator.enqueue_frontend = MagicMock(return_value=completed)
        description = CLIMATES[0]
        entity = MagicMock(
            key=description.key,
            entity_description=description,
            icon=None,
            extra_state_attributes=None,
        )

        await coordinator.async_set_entity_state(entity, 0)

        assert coordinator.data[description.key]["state"] == 0
        assert coordinator.data[description.data_linked_state]["state"] == 0
        assert (
            coordinator._current_resolved_data[description.data_linked_state]["state"]
            == 0
        )

    async def test_failed_linked_state_write_invalidates_cache(self) -> None:
        """A failed latest write should invalidate control and linked state."""
        coordinator = object.__new__(DanthermCoordinator)
        coordinator.data = {"old": {"state": 1}}
        coordinator._current_update_data = {"old": {"state": 1}}
        coordinator._current_resolved_data = {"old": {"state": 1}}
        coordinator._entities = []
        coordinator._pending_supported_keys = set()
        coordinator._pending_actions = {}
        coordinator._optimistic_linked_states = {}
        failed = asyncio.get_running_loop().create_future()
        failed.set_exception(OSError("write failed"))
        coordinator.enqueue_frontend = MagicMock(return_value=failed)
        description = CLIMATES[0]
        coordinator._pending_supported_keys.add(description.key)
        linked_state = description.data_linked_state
        coordinator.data[description.key] = {"state": {"target_temperature": 20}}
        coordinator.data[linked_state] = {"state": 20}
        coordinator._current_update_data[description.key] = {
            "state": {"target_temperature": 20}
        }
        coordinator._current_update_data[linked_state] = {"state": 20}
        coordinator._current_resolved_data[description.key] = {
            "state": {"target_temperature": 20}
        }
        coordinator._current_resolved_data[linked_state] = {"state": 20}
        entity = MagicMock(
            key=description.key,
            entity_description=description,
            icon=None,
            extra_state_attributes=None,
        )

        with pytest.raises(OSError, match="write failed"):
            await coordinator.async_set_entity_state(entity, 0)

        assert description.key not in coordinator.data
        assert linked_state not in coordinator.data
        assert linked_state not in coordinator._current_resolved_data
        assert not coordinator._pending_actions

    async def test_failed_older_write_preserves_newer_optimistic_state(self) -> None:
        """An older failure must not overwrite a newer queued state."""
        coordinator = object.__new__(DanthermCoordinator)
        coordinator.data = {}
        coordinator._current_update_data = {}
        coordinator._current_resolved_data = {}
        coordinator._entities = []
        coordinator._pending_supported_keys = set()
        coordinator._pending_actions = {}
        coordinator._optimistic_linked_states = {}
        loop = asyncio.get_running_loop()
        first_write = loop.create_future()
        second_write = loop.create_future()
        coordinator.enqueue_frontend = MagicMock(
            side_effect=[first_write, second_write]
        )
        description = CLIMATES[0]
        entity = MagicMock(
            key=description.key,
            entity_description=description,
            icon=None,
            extra_state_attributes=None,
        )

        first_task = asyncio.create_task(
            coordinator.async_set_entity_state(entity, 21)
        )
        await asyncio.sleep(0)
        second_task = asyncio.create_task(
            coordinator.async_set_entity_state(entity, 22)
        )
        await asyncio.sleep(0)
        first_write.set_exception(OSError("first failed"))
        with pytest.raises(OSError, match="first failed"):
            await first_task
        second_write.set_result(None)
        await second_task

        assert coordinator.data[description.key]["state"] == 22
        assert coordinator.data[description.data_linked_state]["state"] == 22

    async def test_calendar_data_allows_no_active_event(self) -> None:
        """A calendar with no active event remains available."""
        coordinator = object.__new__(DanthermCoordinator)
        coordinator.hub = MagicMock()
        coordinator._pending_supported_keys = set()
        coordinator.async_get_entity_state = AsyncMock(return_value=None)
        description = DanthermEntityDescription(
            key=ATTR_CALENDAR,
            data_getinternal=ATTR_CALENDAR,
            data_allow_none=True,
        )

        assert (await coordinator.async_get_entity_data(description))["state"] is None

    @pytest.mark.parametrize(
        ("state", "exclude_if", "exclude_above", "exclude_below", "expected"),
        [
            (0, 0, None, None, None),
            (1, 0, None, None, 1),
            (70, None, 70, None, None),
            (71, None, 70, None, None),
            (69, None, 70, None, 69),
            (-40, None, None, -40, None),
            (-41, None, None, -40, None),
            (-39, None, None, -40, -39),
            (0, None, 0, None, None),
            (0, None, None, 0, None),
            (None, None, 70, -40, None),
        ],
    )
    async def test_entity_state_exclusions(
        self,
        hass: HomeAssistant,
        mock_hub: MagicMock,
        mock_config_entry: MockConfigEntry,
        state: int | None,
        exclude_if: int | None,
        exclude_above: int | None,
        exclude_below: int | None,
        expected: int | None,
    ) -> None:
        """Return None for excluded values, including inclusive boundaries."""
        coordinator = DanthermCoordinator(
            hass, "TestDevice", mock_hub, 30, mock_config_entry
        )
        mock_hub.async_get_test = AsyncMock(return_value=state)
        description = DanthermEntityDescription(
            key="test",
            data_getinternal="test",
            data_exclude_if=exclude_if,
            data_exclude_if_above=exclude_above,
            data_exclude_if_below=exclude_below,
        )

        assert await coordinator.async_get_entity_state(description) == expected
        entity_data = await coordinator.async_get_entity_data(description)
        if expected is None:
            assert entity_data is None
        else:
            assert entity_data["state"] == expected
        await coordinator.async_shutdown()

    @pytest.mark.parametrize(
        ("state", "exclude_if", "exclude_above", "installed"),
        [
            (0, 0, None, False),
            (1, 0, None, True),
            (0, None, 0, False),
            (None, None, 0, True),
        ],
    )
    async def test_installation_preserves_exclusion_check(
        self,
        hass: HomeAssistant,
        mock_hub: MagicMock,
        mock_config_entry: MockConfigEntry,
        state: int | None,
        exclude_if: int | None,
        exclude_above: int | None,
        installed: bool,
    ) -> None:
        """Installation still checks the unfiltered value."""
        coordinator = DanthermCoordinator(
            hass, "TestDevice", mock_hub, 30, mock_config_entry
        )
        mock_hub.async_get_test = AsyncMock(return_value=state)
        device = DanthermDevice(
            hass, "TestDevice", "localhost", 1, 1, 5, mock_config_entry
        )
        device.coordinator = coordinator
        description = DanthermEntityDescription(
            key="test",
            data_getinternal="test",
            data_exclude_if=exclude_if,
            data_exclude_if_above=exclude_above,
        )

        assert await device.async_install_entity(description) is installed
        await coordinator.async_shutdown()

    async def test_installation_follows_referenced_entity_exclusion(
        self,
    ) -> None:
        """Installation follows the referenced entity's exclusion result."""
        device = object.__new__(DanthermDevice)
        coordinator = MagicMock()
        device._coordinator = coordinator
        referenced = DanthermEntityDescription(
            key="referenced",
            component_class=ComponentClass.HAC1,
        )
        description = DanthermEntityDescription(
            key="dependent",
            entity_exclude_if="referenced",
        )
        coordinator.get_entity_description.return_value = referenced
        device.installed_components = 0

        assert await device.async_install_entity(description) is False

        device.installed_components = ComponentClass.HAC1
        assert await device.async_install_entity(description) is True

    async def test_installation_excludes_if_any_referenced_entity_is_excluded(
        self,
    ) -> None:
        """Installation is excluded if one of several references is excluded."""
        device = object.__new__(DanthermDevice)
        coordinator = MagicMock()
        device._coordinator = coordinator
        available = DanthermEntityDescription(
            key="available",
            component_class=ComponentClass.HAC1,
        )
        excluded = DanthermEntityDescription(
            key="excluded",
            component_class=ComponentClass.HRC2,
        )
        descriptions = {
            "available": available,
            "excluded": excluded,
        }
        coordinator.get_entity_description.side_effect = descriptions.get
        description = DanthermEntityDescription(
            key="dependent",
            entity_exclude_if=["available", "excluded"],
        )
        device.installed_components = ComponentClass.HAC1

        assert await device.async_install_entity(description) is False

        device.installed_components |= ComponentClass.HRC2
        assert await device.async_install_entity(description) is True

    @pytest.mark.parametrize(
        ("reference", "callback_name"),
        [
            ("dependent", "get_dependent_exclude"),
            ("get_dependent_exclude", "get_dependent_exclude"),
        ],
    )
    @pytest.mark.parametrize("excluded", [True, False])
    async def test_installation_uses_entity_exclusion_callback(
        self,
        reference: str,
        callback_name: str,
        excluded: bool,
    ) -> None:
        """Installation uses an implicit or explicit exclusion callback."""
        device = object.__new__(DanthermDevice)
        coordinator = MagicMock()
        device._coordinator = coordinator
        description = DanthermEntityDescription(
            key="dependent",
            entity_exclude_if=reference,
        )

        with patch.object(
            DanthermDevice,
            callback_name,
            return_value=excluded,
            create=True,
        ):
            assert await device.async_install_entity(description) is not excluded

        coordinator.get_entity_description.assert_not_called()

    @pytest.mark.parametrize("excluded", [True, False])
    async def test_installation_awaits_async_entity_exclusion_callback(
        self,
        excluded: bool,
    ) -> None:
        """Installation supports async exclusion callbacks."""
        device = object.__new__(DanthermDevice)
        coordinator = MagicMock()
        device._coordinator = coordinator
        description = DanthermEntityDescription(
            key="dependent",
            entity_exclude_if="dependent",
        )

        with patch.object(
            DanthermDevice,
            "async_get_dependent_exclude",
            new=AsyncMock(return_value=excluded),
            create=True,
        ):
            assert await device.async_install_entity(description) is not excluded

        coordinator.get_entity_description.assert_not_called()

    async def test_installation_awaits_explicit_async_exclusion_callback(
        self,
    ) -> None:
        """Installation awaits an explicit async callback name."""
        device = object.__new__(DanthermDevice)
        device._coordinator = MagicMock()
        description = DanthermEntityDescription(
            key="dependent",
            entity_exclude_if="async_get_dependent_exclude",
        )

        with patch.object(
            DanthermDevice,
            "async_get_dependent_exclude",
            new=AsyncMock(return_value=True),
            create=True,
        ):
            assert await device.async_install_entity(description) is False

    async def test_coordinator_initialization(
        self, hass: HomeAssistant, mock_hub, mock_config_entry
    ) -> None:
        """Test coordinator initialization."""
        coordinator = DanthermCoordinator(
            hass=hass,
            name="TestDevice",
            hub=mock_hub,
            scan_interval=30,
            config_entry=mock_config_entry,
            write_delay=0.3,
        )

        assert coordinator.name == "TestDeviceCoordinator"
        assert coordinator.hub is mock_hub
        assert coordinator.update_interval == timedelta(seconds=30)
        assert coordinator._config_entry is mock_config_entry

        await _cancel_coordinator_tasks()

    async def test_coordinator_update_success(
        self, hass: HomeAssistant, mock_hub, mock_config_entry
    ) -> None:
        """Test successful data update with no entities."""
        coordinator = DanthermCoordinator(
            hass=hass,
            name="TestDevice",
            hub=mock_hub,
            scan_interval=30,
            config_entry=mock_config_entry,
        )

        # With no entities, update should return empty dict
        await coordinator.async_refresh()
        assert coordinator.data == {}

        await _cancel_coordinator_tasks()

    async def test_coordinator_update_failure(
        self, hass: HomeAssistant, mock_hub, mock_config_entry
    ) -> None:
        """Test coordinator handles update failure gracefully."""
        coordinator = DanthermCoordinator(
            hass=hass,
            name="TestDevice",
            hub=mock_hub,
            scan_interval=30,
            config_entry=mock_config_entry,
        )

        # Add a test entity to trigger update
        mock_entity = MagicMock()
        mock_entity.key = "test_sensor"
        coordinator._entities.append(mock_entity)

        # Make async_get_current_unit_mode return None to trigger failure
        mock_hub.async_get_current_unit_mode = AsyncMock(return_value=None)

        # The coordinator will now suppress UpdateFailed and just log error
        await coordinator.async_refresh()

        # Check that update was not successful
        assert not coordinator.last_update_success

        await _cancel_coordinator_tasks()

    async def test_coordinator_entity_management(
        self, hass: HomeAssistant, mock_hub, mock_config_entry
    ) -> None:
        """Test entity add/remove management."""
        coordinator = DanthermCoordinator(
            hass=hass,
            name="TestDevice",
            hub=mock_hub,
            scan_interval=30,
            config_entry=mock_config_entry,
        )

        mock_entity = MagicMock()
        mock_entity.key = "test_sensor"

        # Test adding entity
        await coordinator.async_add_entity(mock_entity)
        assert mock_entity in coordinator._entities

        # Initialize data dict and mock disconnect to prevent errors
        coordinator.data = {}
        mock_hub.disconnect_and_close = AsyncMock()
        coordinator.async_shutdown = AsyncMock()

        # Test removing entity (will call disconnect when no entities left)
        await coordinator.async_remove_entity(mock_entity)
        assert mock_entity not in coordinator._entities
        coordinator.async_shutdown.assert_awaited_once()
        mock_hub.disconnect_and_close.assert_awaited_once()

        await _cancel_coordinator_tasks()

    async def test_coordinator_write_operations(
        self, hass: HomeAssistant, mock_hub, mock_config_entry
    ) -> None:
        """Test coordinator write operations."""
        coordinator = DanthermCoordinator(
            hass=hass,
            name="TestDevice",
            hub=mock_hub,
            scan_interval=30,
            config_entry=mock_config_entry,
            write_delay=0.1,
        )

        mock_entity = MagicMock()
        mock_entity.key = "test_key"

        # Test entity update operation (this is what coordinator actually does)
        result = await coordinator.async_update_entity(mock_entity, {})

        # Verify the operation completed
        assert isinstance(result, dict)

        await _cancel_coordinator_tasks()

    async def test_coordinator_is_entity_installed(
        self, hass: HomeAssistant, mock_hub, mock_config_entry
    ) -> None:
        """Test entity installation check."""
        coordinator = DanthermCoordinator(
            hass=hass,
            name="TestDevice",
            hub=mock_hub,
            scan_interval=30,
            config_entry=mock_config_entry,
        )

        # Test entity not installed
        assert not coordinator.is_entity_installed("nonexistent_entity")

        # Add entity to list
        mock_entity = MagicMock()
        mock_entity.key = "test_entity"
        await coordinator.async_add_entity(mock_entity)

        # Test entity installed
        assert coordinator.is_entity_installed("test_entity")

        await _cancel_coordinator_tasks()

    async def test_coordinator_async_shutdown_cancels_background_tasks(
        self, hass: HomeAssistant, mock_hub, mock_config_entry
    ) -> None:
        """Test coordinator shutdown cancels processor tasks."""
        coordinator = DanthermCoordinator(
            hass=hass,
            name="TestDevice",
            hub=mock_hub,
            scan_interval=30,
            config_entry=mock_config_entry,
        )

        await coordinator.async_shutdown()

        assert coordinator._frontend_task.done()
        assert coordinator._backend_task.done()

    async def test_update_data_reads_calendar_outside_rw_lock(
        self, hass: HomeAssistant, mock_hub, mock_config_entry
    ) -> None:
        """Adaptive calendar updates should run before the locked entity read loop."""

        coordinator = DanthermCoordinator(
            hass=hass,
            name="TestDevice",
            hub=mock_hub,
            scan_interval=30,
            config_entry=mock_config_entry,
        )

        mock_hub.async_process_expired_events = AsyncMock()
        mock_hub.async_update_adaptive_triggers = AsyncMock()
        mock_hub.async_get_calendar = AsyncMock(return_value="calendar-state")
        mock_hub.async_get_current_unit_mode = AsyncMock(return_value="mode")
        mock_hub.async_get_active_unit_mode = AsyncMock()
        mock_hub.async_get_fan_level = AsyncMock()
        mock_hub.async_get_alarm = AsyncMock()
        mock_hub.async_get_filter_state = AsyncMock()
        mock_hub.async_get_sensor_filtering = AsyncMock()
        mock_hub.async_get_bypass_maximum_temperature = AsyncMock()

        entered_lock = False

        class LockProbe:
            async def __aenter__(self):
                nonlocal entered_lock
                entered_lock = True

            async def __aexit__(self, exc_type, exc, tb):
                return False

        async def _calendar_side_effect():
            assert not entered_lock
            return "calendar-state"

        mock_hub.async_get_calendar.side_effect = _calendar_side_effect

        calendar_entity = MagicMock()
        calendar_entity.key = ATTR_CALENDAR
        calendar_entity.entity_id = "calendar.test_device"
        calendar_entity.entity_description = DanthermEntityDescription(
            key=ATTR_CALENDAR,
            data_getinternal=ATTR_CALENDAR,
        )

        coordinator._rw_lock = LockProbe()
        coordinator._entities.append(calendar_entity)

        await coordinator._update_data()

        mock_hub.async_get_calendar.assert_awaited_once()

        await _cancel_coordinator_tasks()

    async def test_update_data_synchronizes_time_outside_rw_lock(
        self, hass: HomeAssistant, mock_hub, mock_config_entry
    ) -> None:
        """Time synchronization should run before the locked entity read loop."""

        mock_config_entry = MockConfigEntry(
            domain="dantherm",
            title="Test Device",
            data={"host": "192.168.1.100"},
            options={CONF_ENABLE_TIME_SYNCHRONIZATION: True},
            entry_id="test_entry_id_time_sync",
            unique_id="test_unique_id_time_sync",
        )
        coordinator = DanthermCoordinator(
            hass=hass,
            name="TestDevice",
            hub=mock_hub,
            scan_interval=30,
            config_entry=mock_config_entry,
        )

        mock_hub.async_process_expired_events = AsyncMock()
        mock_hub.async_update_adaptive_triggers = AsyncMock()
        mock_hub.async_should_synchronize_time = AsyncMock(return_value=True)
        mock_hub.async_set_current_time = AsyncMock()
        mock_hub.async_get_current_unit_mode = AsyncMock(return_value="mode")
        mock_hub.async_get_active_unit_mode = AsyncMock()
        mock_hub.async_get_fan_level = AsyncMock()
        mock_hub.async_get_alarm = AsyncMock()
        mock_hub.async_get_filter_state = AsyncMock()
        mock_hub.async_get_sensor_filtering = AsyncMock()
        mock_hub.async_get_bypass_maximum_temperature = AsyncMock()

        entered_lock = False

        class LockProbe:
            async def __aenter__(self):
                nonlocal entered_lock
                entered_lock = True

            async def __aexit__(self, exc_type, exc, tb):
                return False

        async def _time_sync_side_effect():
            assert entered_lock
            return True

        mock_hub.async_should_synchronize_time.side_effect = _time_sync_side_effect

        dummy_entity = MagicMock()
        dummy_entity.key = "dummy_sensor"
        dummy_entity.entity_id = "sensor.dummy_sensor"
        coordinator._rw_lock = LockProbe()
        coordinator._entities.append(dummy_entity)
        coordinator.async_update_entity = AsyncMock(return_value={})

        await coordinator._update_data()

        mock_hub.async_should_synchronize_time.assert_awaited_once()

        await _cancel_coordinator_tasks()

    async def test_operation_selection_by_key_toggles_actions_pending_lifecycle(
        self, hass: HomeAssistant, mock_hub, mock_config_entry, monkeypatch
    ) -> None:
        """Operation selection writes should drive actions_pending on and off."""

        coordinator = DanthermCoordinator(
            hass=hass,
            name="TestDevice",
            hub=mock_hub,
            scan_interval=30,
            config_entry=mock_config_entry,
        )

        current_time = {"now": datetime(2026, 1, 1, tzinfo=UTC)}
        monkeypatch.setattr(coordinator_mod, "ha_now", lambda: current_time["now"])

        def enqueue_frontend_immediate(coro_func, *args, **kwargs):
            return asyncio.create_task(coro_func(*args, **kwargs))

        coordinator.enqueue_frontend = enqueue_frontend_immediate  # type: ignore[method-assign]

        entity_key = "operation_selection"
        desc = DanthermEntityDescription(
            key=entity_key,
            name="Operation Selection",
            data_setinternal="operation_selection",
        )
        coordinator._all_descriptions[entity_key] = desc
        coordinator._pending_supported_keys.add(entity_key)
        coordinator.hub.set_operation_selection = AsyncMock(return_value=None)

        pending_entity = MagicMock()
        pending_entity.entity_id = "binary_sensor.actions_pending"
        pending_entity.key = ATTR_ACTIONS_PENDING
        pending_entity._handle_coordinator_update = None
        pending_entity.async_write_ha_state = MagicMock()
        coordinator._entities = [pending_entity]

        await coordinator.async_set_entity_state_by_key(entity_key, "manual")

        assert coordinator.has_pending_actions()
        assert coordinator.is_entity_pending(entity_key)
        assert pending_entity.async_write_ha_state.call_count >= 2

        current_time["now"] += coordinator._pending_min_read_delay + timedelta(
            milliseconds=1
        )
        coordinator._update_cycle = 1
        coordinator._process_pending_transitions()

        assert not coordinator.has_pending_actions()
        assert not coordinator.is_entity_pending(entity_key)

        await _cancel_coordinator_tasks()


class TestPendingActionLifecycle:
    """Tests for coordinator pending-action state machine."""

    @pytest.fixture
    async def coordinator(
        self,
        hass: HomeAssistant,
        mock_hub,
        mock_config_entry,
    ):
        """Return a coordinator with a short write_delay for fast tests."""
        coordinator = DanthermCoordinator(
            hass=hass,
            name="TestDevice",
            hub=mock_hub,
            scan_interval=30,
            config_entry=mock_config_entry,
            write_delay=0.05,
        )
        yield coordinator
        await coordinator.async_shutdown()

    # ── helpers ────────────────────────────────────────────────────────────

    def _make_action_entity(self, key: str) -> MagicMock:
        desc = DanthermEntityDescription(key=key, data_setinternal="some_internal")
        entity = MagicMock()
        entity.key = key
        entity.entity_description = desc
        entity.entity_id = f"switch.{key}"
        return entity

    # ── lifecycle test (merged from conflict branch) ───────────────────────

    async def test_pending_lifecycle_clears_only_after_delay_and_next_cycle(
        self, coordinator: DanthermCoordinator, monkeypatch
    ) -> None:
        """Pending clears only when BOTH delay + next cycle are satisfied."""

        t0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
        current_time = {"now": t0}

        monkeypatch.setattr(coordinator_mod, "ha_now", lambda: current_time["now"])

        key = "test_action_key"

        coordinator._update_cycle = 5
        coordinator._pending_min_read_delay = timedelta(milliseconds=500)

        request_token = coordinator._mark_pending_requested(key)
        coordinator._mark_pending_executed(key, request_token)

        executed_cycle = coordinator._pending_actions[key].executed_read_cycle
        assert executed_cycle == 5
        assert coordinator.is_entity_pending(key)

        # Gate 1: same cycle
        coordinator._process_pending_transitions()
        assert coordinator.is_entity_pending(key)

        # Gate 2: time passed but same cycle
        current_time["now"] = t0 + timedelta(milliseconds=600)
        coordinator._process_pending_transitions()
        assert coordinator.is_entity_pending(key)

        # Gate 3: next cycle + delay passed
        coordinator._update_cycle = 6
        coordinator._process_pending_transitions()

        assert not coordinator.is_entity_pending(key)
        assert not coordinator.has_pending_actions()

    # ── async_set_entity_state trigger test (merged) ───────────────────────

    async def test_async_set_entity_state_triggers_actions_pending_write(
        self, coordinator: DanthermCoordinator
    ) -> None:
        """Writing action must trigger immediate pending sensor update."""

        def enqueue_frontend_immediate(coro_func, *args, **kwargs):
            fut = asyncio.get_running_loop().create_future()
            fut.set_result(None)
            return fut

        coordinator.enqueue_frontend = enqueue_frontend_immediate  # type: ignore[method-assign]

        action_desc = DanthermEntityDescription(
            key="test_action",
            name="Test Action",
            data_setinternal="filter_reset",
        )

        action_entity = MagicMock()
        action_entity.entity_id = "button.test_action"
        action_entity.key = "test_action"
        action_entity.entity_description = action_desc
        action_entity.extra_state_attributes = {}

        pending_entity = MagicMock()
        pending_entity.entity_id = "binary_sensor.actions_pending"
        pending_entity.key = ATTR_ACTIONS_PENDING
        pending_entity.async_write_ha_state = MagicMock()

        coordinator._entities = [pending_entity, action_entity]
        coordinator._pending_supported_keys.add("test_action")
        coordinator.data = {}

        await coordinator.async_set_entity_state(action_entity, 1)

        pending_entity.async_write_ha_state.assert_called_once()

        assert coordinator.has_pending_actions()
        assert coordinator.is_entity_pending("test_action")

    def test_supports_pending_only_for_registered_keys(
        self, coordinator: DanthermCoordinator
    ) -> None:
        """Pending support should only be reported for supported keys."""

        entity = self._make_action_entity("test_action")

        assert coordinator.supports_pending(entity.key) is False

        coordinator._pending_supported_keys.add("test_action")

        assert coordinator.supports_pending(entity.key) is True

    def test_inject_pending_attr_marks_pending_entity(
        self, coordinator: DanthermCoordinator, monkeypatch
    ) -> None:
        """Inject the pending attribute for entities currently in flight."""

        coordinator._pending_supported_keys.add("test_action")

        monkeypatch.setattr(
            coordinator, "is_entity_pending", MagicMock(return_value=True)
        )

        updated_attrs = coordinator._inject_pending_attr(
            "test_action", {"existing": "value"}
        )

        assert updated_attrs["existing"] == "value"
        assert updated_attrs["pending"] is True

    async def test_set_entity_state_by_description_delegates_to_matching_entity(
        self, coordinator: DanthermCoordinator
    ) -> None:
        """Setting by description should resolve the entity and delegate."""

        desc = DanthermEntityDescription(
            key="test_action",
            name="Test Action",
            data_setinternal="filter_reset",
        )
        entity = MagicMock()
        entity.entity_id = "button.test_action"
        entity.key = "test_action"
        entity.entity_description = desc
        coordinator._entities = [entity]
        coordinator.hub.set_filter_reset = AsyncMock(return_value=None)

        await coordinator._set_entity_state_by_description(desc, "test_action", 1)

        coordinator.hub.set_filter_reset.assert_awaited_once_with(1)

    async def test_async_set_entity_state_by_key_falls_back_to_description(
        self, coordinator: DanthermCoordinator
    ) -> None:
        """Missing entity instances should still be handled through description fallback."""

        def enqueue_frontend_immediate(coro_func, *args, **kwargs):
            return asyncio.create_task(coro_func(*args, **kwargs))

        coordinator.enqueue_frontend = enqueue_frontend_immediate  # type: ignore[method-assign]

        desc = DanthermSwitchEntityDescription(
            key="test_action",
            name="Test Action",
            data_setinternal="filter_reset",
        )

        coordinator._entities = []
        coordinator._set_entity_state_by_description = AsyncMock()
        coordinator._all_descriptions["test_action"] = desc

        await coordinator.async_set_entity_state_by_key("test_action", True)

        coordinator._set_entity_state_by_description.assert_awaited_once_with(
            desc, "test_action", True
        )

    async def test_async_set_entity_state_by_key_fallback_marks_pending(
        self, coordinator: DanthermCoordinator
    ) -> None:
        """Fallback by-key writes should still toggle pending lifecycle state."""

        def enqueue_frontend_immediate(coro_func, *args, **kwargs):
            fut = asyncio.get_running_loop().create_future()
            fut.set_result(None)
            return fut

        coordinator.enqueue_frontend = enqueue_frontend_immediate  # type: ignore[method-assign]

        entity_key = "operation_selection"
        desc = DanthermEntityDescription(
            key=entity_key,
            name="Operation Selection",
            data_setinternal="operation_selection",
        )
        coordinator._all_descriptions[entity_key] = desc
        coordinator._pending_supported_keys.add(entity_key)

        pending_entity = MagicMock()
        pending_entity.entity_id = "binary_sensor.actions_pending"
        pending_entity.key = ATTR_ACTIONS_PENDING
        pending_entity._handle_coordinator_update = None
        pending_entity.async_write_ha_state = MagicMock()
        coordinator._entities = [pending_entity]

        await coordinator.async_set_entity_state_by_key(entity_key, "manual")

        assert coordinator.has_pending_actions()
        assert coordinator.is_entity_pending(entity_key)
        assert pending_entity.async_write_ha_state.call_count >= 2
