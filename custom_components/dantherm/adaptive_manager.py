"""Adaptive management implementation."""

from __future__ import annotations

from collections import deque
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.components.calendar import CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_HOME, STATE_OFF, STATE_ON, STATE_UNKNOWN
from homeassistant.core import _LOGGER, HomeAssistant
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util.dt import DEFAULT_TIME_ZONE, now as ha_now, parse_datetime

from .const import DOMAIN
from .device_map import (
    ADAPTIVE_TRIGGERS,
    ATTR_BOOST_MODE,
    ATTR_BOOST_MODE_TIMEOUT,
    ATTR_BOOST_OPERATION_SELECTION,
    ATTR_CALENDAR,
    ATTR_ECO_MODE,
    ATTR_ECO_MODE_TIMEOUT,
    ATTR_ECO_OPERATION_SELECTION,
    ATTR_HOME_MODE,
    ATTR_HOME_MODE_TIMEOUT,
    ATTR_HOME_OPERATION_SELECTION,
    ATTR_OPERATION_SELECTION,
    CONF_BOOST_MODE_TRIGGER,
    CONF_ECO_MODE_TRIGGER,
    CONF_HOME_MODE_TRIGGER,
    CONF_LINK_TO_PRIMARY_CALENDAR,
    STATE_BOOST,
    STATE_ECO,
    STATE_FIREPLACE,
    STATE_NIGHT,
    STATE_PRIORITIES,
)
from .helpers import is_primary_entry, set_device_entities_enabled_from_key
from .translations import async_get_adaptive_state_from_summary

# This is used to represent the minimum datetime value in the system.
MIN_DATETIME = datetime.min.replace(tzinfo=DEFAULT_TIME_ZONE)

# This is used to represent the maximum datetime value in the system.
MAX_DATETIME = datetime.max.replace(tzinfo=DEFAULT_TIME_ZONE)


def _to_datetime(dt: date | datetime) -> datetime:
    """Convert date or datetime to datetime."""
    if isinstance(dt, datetime):
        return dt
    return datetime.combine(dt, datetime.min.time(), tzinfo=DEFAULT_TIME_ZONE)


class DanthermAdaptiveManager:
    """Manage adaptive states and triggers for Dantherm devices."""

    def __init__(self, hass: HomeAssistant, config_entry: ConfigEntry | None) -> None:
        """Init adaptive manager."""
        self._hass = hass
        self._config_entry = config_entry
        self._calendar = None
        self._startup_restore_operation: str | None = None

        # Timeout for the earliest operation change
        self._operation_change_timeout = MIN_DATETIME

        # List of active calendar events
        self._active_calendar_events: list[CalendarEvent] = []

        # Stack to manage adaptive events
        self.events = AdaptiveEventStack()

        self._adaptive_triggers: dict[str, dict[str, Any]] = {
            CONF_BOOST_MODE_TRIGGER: {
                "name": "boost",
                "associated_entities": [
                    ATTR_BOOST_MODE,
                    ATTR_BOOST_MODE_TIMEOUT,
                    ATTR_BOOST_OPERATION_SELECTION,
                ],
                "detected": None,
                "undetected": None,
                "timeout": None,
                "trigger": None,
                "unsub": None,
            },
            CONF_ECO_MODE_TRIGGER: {
                "name": "eco",
                "associated_entities": [
                    ATTR_ECO_MODE,
                    ATTR_ECO_MODE_TIMEOUT,
                    ATTR_ECO_OPERATION_SELECTION,
                ],
                "detected": None,
                "undetected": None,
                "timeout": None,
                "trigger": None,
                "unsub": None,
            },
            CONF_HOME_MODE_TRIGGER: {
                "name": "home",
                "associated_entities": [
                    ATTR_HOME_MODE,
                    ATTR_HOME_MODE_TIMEOUT,
                    ATTR_HOME_OPERATION_SELECTION,
                ],
                "detected": None,
                "undetected": None,
                "timeout": None,
                "trigger": None,
                "unsub": None,
            },
        }

    # Mixin methods - implemented in DanthermDevice class
    def get_device_id(self) -> str | None:
        """Get device ID - implemented in DanthermDevice."""
        raise NotImplementedError("This method is implemented in DanthermDevice")

    def _get_entity_state_from_coordinator(
        self, entity: str, default: Any = None
    ) -> Any:
        """Get entity state from coordinator - implemented in DanthermDevice."""
        raise NotImplementedError("This method is implemented in DanthermDevice")

    def get_current_operation(self) -> str | None:
        """Get current operation - implemented in DanthermDevice."""
        raise NotImplementedError("This method is implemented in DanthermDevice")

    def get_device_entities(self) -> list[Any]:
        """Get device entities - implemented in DanthermDevice."""
        raise NotImplementedError("This method is implemented in DanthermDevice")

    async def set_operation_selection(self, operation: str) -> None:
        """Set operation selection - implemented in DanthermDevice."""
        raise NotImplementedError("This method is implemented in DanthermDevice")

    @property
    def coordinator(self) -> Any:
        """Coordinator property - implemented in DanthermDevice."""
        raise NotImplementedError("This property is implemented in DanthermDevice")

    @coordinator.setter
    def coordinator(self, value: Any) -> None:
        """Set coordinator - for testing purposes."""
        # This setter is mainly for test mocking

    async def async_set_up_adaptive_manager(self) -> None:
        """Enable/disable associated entities based on configured adaptive triggers."""
        device_id = self.get_device_id()
        if not device_id:
            _LOGGER.error("Cannot set up adaptive manager: no device ID found")
            return

        if self._config_entry is None:
            _LOGGER.error("Cannot set up adaptive manager: no config entry")
            return

        # Enable/disable associated entities based on triggers
        any_trigger_available = False
        for trigger in ADAPTIVE_TRIGGERS:
            trigger_entity = self._config_entry.options.get(trigger)
            enabled = bool(trigger_entity)
            any_trigger_available |= enabled

            trigger_data = self._adaptive_triggers.get(trigger)
            if not trigger_data:
                _LOGGER.debug("No data for trigger: %s", trigger)
                continue

            for entity_key in trigger_data["associated_entities"]:
                set_device_entities_enabled_from_key(
                    self._hass, device_id, entity_key, enabled
                )

        # Resolve calendar reference:
        domain_data = self._hass.data.get(DOMAIN, {}) or {}
        if is_primary_entry(self._hass, self._config_entry.entry_id) or bool(
            self._config_entry.options.get(CONF_LINK_TO_PRIMARY_CALENDAR, True)
        ):
            self._calendar = domain_data.get(ATTR_CALENDAR)
        else:
            entry_data = domain_data.get(self._config_entry.entry_id, {}) or {}
            self._calendar = entry_data.get(ATTR_CALENDAR)

        # Clean up stale events on startup
        removed_count, restore_operation = self.cleanup_stale_events()
        if removed_count > 0:
            _LOGGER.info("Startup cleanup removed %d stale events", removed_count)
        if restore_operation is not None:
            self._startup_restore_operation = restore_operation

    async def async_restore_pending_startup_operation(self) -> None:
        """Restore a persisted operation after the first successful poll."""
        restore_operation = self._startup_restore_operation
        if restore_operation is None:
            return

        current_operation = self.get_current_operation()
        if current_operation is None:
            return

        await self._set_adaptive_target_operation(
            restore_operation, current_operation
        )
        self._startup_restore_operation = None

    def _calculate_event_end_time(self, event: CalendarEvent) -> datetime:
        """Calculate the proper end time for a calendar event.

        For recurring events, we need to be careful not to use the end time of the
        entire series, but rather the end time of this specific occurrence.

        Args:
            event: The calendar event

        Returns:
            The proper end time for this event occurrence
        """
        # Check if this is a recurring event by looking for rrule attribute
        has_rrule = hasattr(event, "rrule") and event.rrule

        if has_rrule:
            # For recurring events, calculate the duration and apply it to this occurrence
            duration = _to_datetime(event.end) - _to_datetime(event.start)
            calculated_end = _to_datetime(event.start) + duration

            # Sanity check: if calculated end is too far in the future (more than 1 year),
            # limit it to a reasonable duration (max 24 hours)
            max_end = _to_datetime(event.start) + timedelta(hours=24)
            if calculated_end > _to_datetime(event.start) + timedelta(days=365):
                _LOGGER.warning(
                    "Recurring event %s has suspicious duration, limiting to 24 hours. "
                    "Original end: %s, calculated: %s",
                    event.summary,
                    event.end,
                    calculated_end,
                )
                calculated_end = max_end

            _LOGGER.debug(
                "Recurring event %s: original end=%s, calculated end=%s (duration: %s)",
                event.summary,
                event.end,
                calculated_end,
                duration,
            )
            return calculated_end

        # For single events, use the end time directly, but with sanity check
        if _to_datetime(event.end) > _to_datetime(event.start) + timedelta(days=365):
            _LOGGER.warning(
                "Single event %s has suspicious end time: %s, limiting to 24 hours",
                event.summary,
                event.end,
            )
            return _to_datetime(event.start) + timedelta(hours=24)
        return _to_datetime(event.end)

    async def async_set_up_tracking_for_adaptive_triggers(self) -> None:
        """Set up tracking for adaptive triggers."""
        if self._config_entry is None:
            _LOGGER.error("Cannot set up tracking: no config entry")
            return

        for trigger in ADAPTIVE_TRIGGERS:
            trigger_entity = self._config_entry.options.get(trigger)
            if trigger_entity:
                trigger_data = self._adaptive_triggers[trigger]

                if trigger_entity != trigger_data["trigger"]:
                    if trigger_data["unsub"]:
                        trigger_data["unsub"]()  # remove previous listener
                    trigger_data["trigger"] = trigger_entity
                    if trigger_data["trigger"]:
                        trigger_data["unsub"] = async_track_state_change_event(
                            self._hass,
                            [trigger_data["trigger"]],
                            getattr(
                                self,
                                f"_{trigger_data['name']}_mode_trigger_changed",
                            ),
                        )

    async def async_initialize_adaptive_triggers(self) -> None:
        """Initialize adaptive triggers."""

        for trigger_name, mode_data in self._adaptive_triggers.items():
            # Get trigger entity and skip if not available
            trigger_entity = mode_data["trigger"]
            if not trigger_entity:
                continue

            # Get the trigger entity state
            state = self._hass.states.get(trigger_entity)
            if state is None:
                continue

            # Look up the event for this trigger
            event = self.lookup_event(mode_data["name"])
            if event is None:
                continue

            mode_data["timeout"] = event["end_time"]

            _LOGGER.debug(
                "Adaptive trigger '%s': timeout=%s",
                trigger_name,
                mode_data["timeout"],
            )

    async def _adaptive_trigger_changed(self, trigger: str, event: Any) -> None:
        """Mode trigger state change callback."""

        # Skip, if old state is None or Unknown
        old_state = event.data.get("old_state")
        if old_state is None or old_state.state == STATE_UNKNOWN:
            return

        # Skip, if new state is None
        new_state = event.data.get("new_state")
        if new_state is None:
            return

        # Check if state is detected
        mode_data = self._adaptive_triggers[trigger]
        if new_state.state == STATE_ON:
            mode_data["detected"] = ha_now()
            _LOGGER.debug("%s detected!", trigger.capitalize())

        # Check if state is undetected
        elif new_state.state == STATE_OFF:
            mode_data["undetected"] = ha_now()
            _LOGGER.debug("%s undetected!", trigger.capitalize())

    async def async_update_adaptive_triggers(self) -> None:
        """Update adaptive triggers."""

        if self._is_operation_change_pending():
            _LOGGER.debug(
                "Skipping adaptive trigger update while operation selection is pending"
            )
            return

        triggers_to_process = []
        now = ha_now()

        for trigger_name, mode_data in self._adaptive_triggers.items():
            # Skip if there is no trigger
            if not mode_data.get("trigger"):
                continue

            detected_time = mode_data["detected"]
            undetected_time = mode_data["undetected"]
            timeout_time = mode_data["timeout"]

            sort_time = MAX_DATETIME
            if detected_time:
                if undetected_time:
                    # If 'undetected' is older than 'detected',
                    # reset 'undetected'
                    if undetected_time < detected_time:
                        mode_data["undetected"] = None
                sort_time = detected_time
            elif undetected_time:
                sort_time = undetected_time
            elif timeout_time and timeout_time < now:
                sort_time = timeout_time

            triggers_to_process.append((sort_time, trigger_name))

        # Sort triggers by priority (earliest first)
        triggers_to_process.sort(key=lambda x: x[0])

        # Process all triggers in order
        for _, trigger_name in triggers_to_process:
            await self._update_adaptive_trigger_state(trigger_name)

    async def _update_adaptive_trigger_state(self, trigger_name: str) -> None:
        """Update adaptive trigger state."""

        if self._is_operation_change_pending():
            _LOGGER.debug(
                "Skipping adaptive trigger state update for %s while operation selection is pending",
                trigger_name,
            )
            return

        mode_name = trigger_name.split("_", maxsplit=1)[0]
        # Check if mode is switch on
        if not self._get_entity_state_from_coordinator(f"{mode_name}_mode", False):
            return

        mode_data = self._adaptive_triggers[trigger_name]

        if mode_data["detected"]:  # Check if the trigger is detected
            # Set new trigger timeout
            mode_data["timeout"] = self._get_adaptive_trigger_timeout(mode_name)

            # Check if this is not a repeated detection
            if not self.event_exists(mode_name):
                # Check if operation mode change timeout has passed
                if ha_now() < self._operation_change_timeout:
                    return

                current_operation = self.get_current_operation()

                # Get the trigger target operation from it's selection entity
                target_operation = self._get_entity_state_from_coordinator(
                    f"{mode_name}_operation_selection", None
                )

                # Push the new event to the stack
                if self.push_event(
                    mode_name,
                    current_operation,
                    target_operation,
                    end_time=mode_data["timeout"],
                ):
                    # Set the target operation if it is different from the current operation
                    await self._set_adaptive_target_operation(
                        target_operation, current_operation
                    )
            else:
                # Update the event with the new timeout
                self.update_event(mode_name, end_time=mode_data["timeout"])

            mode_data["detected"] = None

        elif mode_data["undetected"]:  # Check if the trigger is undetected
            # Set new trigger timeout
            mode_data["timeout"] = self._get_adaptive_trigger_timeout(mode_name)

            # Update the event with the new timeout
            self.update_event(mode_name, end_time=mode_data["timeout"])

            mode_data["undetected"] = None

        else:
            # If the trigger is still on extend the timeout
            state = self._hass.states.get(mode_data["trigger"])
            if state and state.state == STATE_ON:
                # Set new trigger timeout
                mode_data["timeout"] = self._get_adaptive_trigger_timeout(mode_name)

                # Update the event with the new timeout
                self.update_event(mode_name, end_time=mode_data["timeout"])
            else:
                mode_data["timeout"] = None

    async def async_update_adaptive_calendar(self) -> None:
        """Update adaptive calendar events."""

        if self._calendar is None:
            return

        if self._is_operation_change_pending():
            _LOGGER.debug(
                "Skipping adaptive calendar processing while operation selection is pending"
            )
            return

        events = await self._calendar.async_get_active_events()
        # Check for events that have ended
        for event in self._active_calendar_events:
            if event not in events:
                if self._calendar.event_exists(event):
                    _LOGGER.debug("Ending calendar event: %s", event)
                    await self._update_adaptive_calendar_state("end", event)
                else:
                    _LOGGER.debug("Deleted calendar event: %s", event)
                    await self._update_adaptive_calendar_state("deleted", event)
        # Check for new events
        for event in events:
            if event not in self._active_calendar_events:
                _LOGGER.debug("Starting calendar event: %s", event)
                await self._update_adaptive_calendar_state("start", event)

        # Update the active calendar events
        self._active_calendar_events = events

    async def _update_adaptive_calendar_state(
        self, action: str, event: CalendarEvent
    ) -> None:
        """Update adaptive calendar state based on action."""

        if self._is_operation_change_pending():
            _LOGGER.debug(
                "Skipping adaptive calendar state change while operation selection is pending"
            )
            return

        event_id = getattr(event, "uid", None)
        # Parse the event to get the target operation (use your translation/key lookup)
        operation = await async_get_adaptive_state_from_summary(
            self._hass, event.summary
        )
        if not operation:
            _LOGGER.debug("No valid operation found in event %s", event)
            return

        # Calculate proper end_time for the event
        event_end = self._calculate_event_end_time(event)

        current_operation = self.get_current_operation()

        switch_map = {
            STATE_BOOST,
            STATE_ECO,
            STATE_FIREPLACE,
            STATE_HOME,
            STATE_NIGHT,
        }

        if operation in switch_map:
            # If the event is a switch operation, update the state of the entity
            entities = self.get_device_entities()
            entity = next(
                (
                    e
                    for e in entities
                    if e.translation_key
                    and e.translation_key.endswith(f"{operation}_mode")
                ),
                None,
            )
            if entity:
                state = None
                if action == "start":
                    state = True
                elif action == "end":
                    state = False

                await self.coordinator.async_set_entity_state_from_entity_id(
                    entity.entity_id, state
                )

            return

        # Check if operation mode change timeout has passed
        if ha_now() < self._operation_change_timeout:
            return

        target_operation = None

        if action == "start":
            # Push event to the event stack and set operation if the event becomes the top most event
            if self.push_event(
                operation,
                current_operation,
                operation,
                event_id=event_id,
                end_time=event_end,
            ):
                target_operation = operation

        elif action == "end":
            # Ending events will be handled when the event expires
            pass

        elif action == "deleted":
            # Pop event from the event stack and set operation if the event is the top most event
            target_operation = self.pop_event(operation, event_id=event_id)

        # Set the target operation if it is different from the current operation
        await self._set_adaptive_target_operation(target_operation, current_operation)

    async def async_process_expired_events(self) -> None:
        """Process expired events."""

        if self._is_operation_change_pending():
            _LOGGER.debug(
                "Skipping expired adaptive event processing while operation selection is pending"
            )
            return

        if self.get_current_operation() is None:
            _LOGGER.debug("Deferring expired adaptive events until state is available")
            return

        while (event := self.expired_event()) is not None:
            # Check if operation mode change timeout has passed
            if ha_now() < self._operation_change_timeout:
                return

            # Remove event from stack
            target_operation = self.remove_event(event)
            if target_operation:
                current_operation = self.get_current_operation()

                # Set the target operation if it is different from the current operation
                await self._set_adaptive_target_operation(
                    target_operation, current_operation
                )

    async def _boost_mode_trigger_changed(self, event: Any) -> None:
        """Boost trigger state change callback."""
        if self._get_entity_state_from_coordinator(ATTR_BOOST_MODE):
            await self._adaptive_trigger_changed(CONF_BOOST_MODE_TRIGGER, event)

    async def _eco_mode_trigger_changed(self, event: Any) -> None:
        """Eco trigger state change callback."""
        if self._get_entity_state_from_coordinator(ATTR_ECO_MODE):
            await self._adaptive_trigger_changed(CONF_ECO_MODE_TRIGGER, event)

    async def _home_mode_trigger_changed(self, event: Any) -> None:
        """Home trigger state change callback."""
        if self._get_entity_state_from_coordinator(ATTR_HOME_MODE):
            await self._adaptive_trigger_changed(CONF_HOME_MODE_TRIGGER, event)

    async def _set_adaptive_target_operation(
        self, target_operation: str | None, current_operation: str | None
    ) -> None:
        """Set the adaptive target operation."""
        current_time = ha_now()

        # Change the operation mode if any and different from the current operation
        if not target_operation or target_operation == current_operation:
            return

        # Set the operation change timeout
        self._operation_change_timeout = current_time + timedelta(
            minutes=2
        )  # Default timeout

        _LOGGER.info("Target operation = %s", target_operation)

        if self.coordinator is not None:
            await self.coordinator.async_set_entity_state_by_key(
                ATTR_OPERATION_SELECTION, target_operation
            )
            return

        await self.set_operation_selection(target_operation)

    def _is_operation_change_pending(self) -> bool:
        """Return True when operation selection write is currently pending."""
        if self.coordinator is None:
            return False

        return bool(self.coordinator.is_entity_pending(ATTR_OPERATION_SELECTION))

    def _get_adaptive_trigger_timeout(self, mode_name: str) -> datetime:
        """Get adaptive trigger timeout."""
        minutes = self._get_entity_state_from_coordinator(f"{mode_name}_mode_timeout", 5)
        return ha_now() + timedelta(minutes=minutes)

    def push_event(
        self,
        event_name: str,
        current_operation: str | None,
        new_operation: str | None,
        event_id: str | None = None,
        end_time: datetime | None = None,
    ) -> bool:
        """Push event to event stack."""
        result = self.events.push(
            event_name,
            current_operation,
            new_operation,
            event_id=event_id,
            end_time=end_time,
        )
        _LOGGER.debug("Push events: %s", self.events)
        return result

    def update_event(
        self,
        event_name: str,
        event_id: str | None = None,
        end_time: datetime | None = None,
    ) -> bool:
        """Update event in event stack."""
        result = self.events.update(event_name, event_id=event_id, end_time=end_time)
        _LOGGER.debug("Update events: %s", self.events)
        return result

    def pop_event(self, event_name: str, event_id: str | None = None) -> str | None:
        """Pop event from event stack."""
        operation = self.events.pop_event(event_name, event_id=event_id)
        _LOGGER.debug("Pop events: %s = %s", event_name, operation)
        return operation

    def lookup_event(
        self, event_name: str, event_id: str | None = None
    ) -> dict[str, Any] | None:
        """Lookup event in event stack."""
        event = self.events.lookup(event_name, event_id=event_id)
        _LOGGER.debug("Lookup events: %s = %s", event_name, event)
        return event

    def expired_event(self) -> dict[str, Any] | None:
        """Expire event in event stack."""
        result = self.events.expired()
        _LOGGER.debug("Expired event: %s", result)
        return result

    def event_exists(self, event_name: str) -> bool:
        """Check if event exists."""
        return self.events.exists(event_name)

    def remove_event(self, event: dict[str, Any]) -> str | None:
        """Remove event from event stack."""
        operation = self.events.remove_item(event)
        _LOGGER.debug("Remove events: %s = %s", event, operation)
        return operation

    def cleanup_stale_events(self) -> tuple[int, str | None]:
        """Clean up stale events from the event stack.

        This method removes events that have event_ids that no longer exist in the calendar.

        Returns:
            Number of events removed and the operation to restore, if the top event was removed.
        """
        if not self.events:
            return 0, None

        removed_count = 0
        restore_operation: str | None = None

        # Create a list of events to remove to avoid modifying deque during iteration
        events_to_remove = []

        # Get all current calendar event IDs if calendar is available
        valid_event_ids: set[str] = set()
        if self._calendar:
            try:
                # Get all stored events from calendar to check against
                calendar_events = getattr(self._calendar, "_events", [])
                valid_event_ids = {
                    getattr(event, "uid", None)
                    for event in calendar_events
                    if hasattr(event, "uid")
                }
                _LOGGER.debug(
                    "Found %d valid event IDs in calendar: %s",
                    len(valid_event_ids),
                    valid_event_ids,
                )
            except (AttributeError, TypeError) as ex:
                _LOGGER.warning(
                    "Could not retrieve calendar events for cleanup: %s", ex
                )

        for event in self.events:
            event_id = event.get("event_id")
            should_remove = False
            reason = ""

            # Check if event has an event_id and calendar is available
            if event_id and self._calendar:
                if event_id not in valid_event_ids:
                    should_remove = True
                    reason = f"event_id '{event_id}' no longer exists in calendar"

            if should_remove:
                events_to_remove.append(event)
                _LOGGER.warning(
                    "Removing stale event: %s, %s", event.get("event"), reason
                )

        # Remove the stale events
        for event in events_to_remove:
            was_top = self.events.top() is event
            operation = self.events.remove_item(event)
            if was_top:
                restore_operation = operation
            removed_count += 1

        if removed_count > 0:
            _LOGGER.info(
                "Cleanup removed %d stale events from event stack", removed_count
            )

        return removed_count, restore_operation


class AdaptiveEventStack(deque[dict[str, Any]]):
    """Event Stack with priority and previous operation tracking."""

    def __init__(self) -> None:
        """Initialize the adaptive event stack."""
        super().__init__()
        self._calendar = None  # Will be set by the calendar entity

    def set_calendar(self, calendar: Any) -> None:
        """Set the calendar reference for event validation."""
        self._calendar = calendar

    def clear_all_events(self) -> int:
        """Clear all events from the stack.

        Returns:
            Number of events removed
        """
        removed_count = len(self)
        self.clear()
        return removed_count

    def push(
        self,
        event: str,
        current_operation: str | None,
        new_operation: str | None,
        event_id: str | None = None,
        end_time: datetime | None = None,
    ) -> bool:
        """Push an event onto the stack based on priority.

        Returns True if the event becomes the top event, otherwise False.
        """
        for item in self:
            if item["event"] == event and item.get("event_id", None) == event_id:
                # Update operation and reposition in stack
                super().remove(item)
                break

        insert_at = len(self)
        for idx, item in enumerate(self):
            if STATE_PRIORITIES.get(event, 0) >= STATE_PRIORITIES.get(item["event"], 0):
                insert_at = idx
                break
            if item["event"] == event and item.get("event_id", None) != event_id:
                insert_at = idx
                break

        if insert_at == 0:
            self.appendleft(
                self._make_item(event, current_operation, end_time, event_id)
            )
            return True

        previous_op = self[insert_at - 1]["previous"]
        self[insert_at - 1]["previous"] = new_operation
        self.insert(insert_at, self._make_item(event, previous_op, end_time, event_id))
        return False

    def update(
        self, event: str, event_id: str | None = None, end_time: datetime | None = None
    ) -> bool:
        """Update the end_time for an existing event to given end_time."""
        for item in self:
            if item["event"] == event and item.get("event_id") == event_id:
                item["end_time"] = end_time
                return True
        return False

    def pop_event(self, event: str, event_id: str | None = None) -> str | None:
        """Remove an event (and optional ID) from the stack and adjust operation if needed.

        Returns the operation of the removed event if it was the top event, otherwise None.
        """
        for idx, item in enumerate(self):
            if item["event"] == event and item.get("event_id", None) == event_id:
                removed_item = item
                super().remove(removed_item)

                if idx == 0:
                    return (
                        str(removed_item["previous"])
                        if removed_item["previous"] is not None
                        else None
                    )

                self[idx - 1]["previous"] = removed_item["previous"]
                return None

        return None

    def exists(self, event: str, event_id: str | None = None) -> bool:
        """Check if an event with optional ID exists in the stack."""
        return any(
            item["event"] == event and item.get("event_id", None) == event_id
            for item in self
        )

    def lookup(self, event: str, event_id: str | None = None) -> dict[str, Any] | None:
        """Look up the operation for a given event and optional ID in the stack."""
        for item in reversed(self):
            if item["event"] == event and item.get("event_id", None) == event_id:
                return dict(item)  # Cast to ensure proper type
        return None

    def expired(self) -> dict[str, Any] | None:
        """Return the oldest expired event in the stack, or None if none are expired."""
        now = ha_now()
        expired_items = [
            item
            for item in self
            if item.get("end_time") is not None
            and isinstance(item["end_time"], datetime)
            and item["end_time"] < now
        ]
        if not expired_items:
            return None
        # Return the one with the earliest end_time
        return dict(
            min(
                expired_items,
                key=lambda item: item["end_time"],
            )
        )

    def remove_item(self, value: dict[str, Any]) -> str | None:
        """Remove an item from the stack.

        Returns the operation of the removed event if it was the top event, otherwise None.
        """
        try:
            idx = self.index(value)
        except ValueError:
            return None

        super().remove(value)
        if idx == 0:
            return value.get("previous")

        self[idx - 1]["previous"] = value.get("previous")
        return None

    def top(self) -> dict[str, Any] | None:
        """Return the top event of the stack."""
        return self[0] if self else None

    def is_top(self, event: str, event_id: str | None = None) -> bool:
        """Check if the given event (and optional ID) is the top event in the stack."""
        return (
            bool(self)
            and self[0]["event"] == event
            and self[0].get("event_id", None) == event_id
        )

    def to_list(self) -> list[dict[str, Any]]:
        """Convert the event stack to a list of items."""
        result = []
        for item in self:
            d = dict(item)
            if isinstance(d.get("end_time"), datetime):
                d["end_time"] = d["end_time"].isoformat()
            result.append(d)
        return result

    @classmethod
    def from_list(cls, items: list[dict[str, Any]]) -> AdaptiveEventStack:
        """Create an event stack from a list of items."""
        stack = cls()
        for item in items:
            d = dict(item)
            if "end_time" in d and isinstance(d["end_time"], str):
                dt = parse_datetime(d["end_time"])
                d["end_time"] = dt if dt is not None else None
            stack.append(d)
        return stack

    def __repr__(self) -> str:
        """Return a string representation of the event stack."""
        return f"{self.to_list()}"

    def _make_item(
        self,
        event: str,
        operation: str | None,
        end_time: datetime | None = None,
        event_id: str | None = None,
    ) -> dict[str, Any]:
        """Create an item for the stack."""
        item: dict[str, Any] = {"event": event}
        if event_id is not None:
            item["event_id"] = event_id
        item["previous"] = operation
        item["end_time"] = end_time
        return item
