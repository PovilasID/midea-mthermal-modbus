"""Base entity for the Midea M-Thermal (Modbus) integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import MideaCoordinator

type EnabledFn = Callable[[MideaCoordinator], bool]


@dataclass(frozen=True, kw_only=True)
class MideaDescriptionMixin:
    """Extra fields shared by every entity description of this integration."""

    address: int | None = None
    enabled_fn: EnabledFn | None = None


class MideaEntity(CoordinatorEntity[MideaCoordinator]):
    """Common behaviour: unique id, device info, availability."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: MideaCoordinator, description: EntityDescription
    ) -> None:
        """Initialise the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{description.key}"
        self._attr_device_info = coordinator.device_info
        enabled_fn = getattr(description, "enabled_fn", None)
        if enabled_fn is not None:
            self._attr_entity_registry_enabled_default = bool(enabled_fn(coordinator))
        address = getattr(description, "address", None)
        if address is not None and address in coordinator.unavailable:
            # The controller does not implement this register: keep the entity
            # out of the way unless the user enables it on purpose.
            self._attr_entity_registry_enabled_default = False

    @property
    def available(self) -> bool:
        """Unavailable when the gateway is down or the register was never read."""
        if not super().available:
            return False
        address = getattr(self.entity_description, "address", None)
        if address is None:
            return True
        return self.coordinator.raw(address) is not None
