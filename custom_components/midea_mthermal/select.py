"""Select entities (enumerated registers) for the Midea M-Thermal integration."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import MideaConfigEntry
from .entity import MideaDescriptionMixin, MideaEntity
from .registers import (
    CURVE_NAMES,
    EMISSION_NAMES,
    FORCED_NAMES,
    MODE_NAMES,
    REG_CURVE_ZONE1,
    REG_CURVE_ZONE2,
    REG_EMISSION_TYPE,
    REG_FORCED_DHW,
    REG_FORCED_IBH,
    REG_FORCED_TBH,
    REG_MODE,
    REG_SILENT_LEVEL,
    REG_SOLAR,
    SILENT_LEVEL_NAMES,
    SOLAR_FUNCTION_NAMES,
)


@dataclass(frozen=True, kw_only=True)
class MideaSelectDescription(MideaDescriptionMixin, SelectEntityDescription):
    """An enumerated (bit) field of a register."""

    options_map: dict[int, str]
    shift: int = 0
    mask: int = 0xFFFF


CONFIG = EntityCategory.CONFIG


def _sel(
    key: str,
    name: str,
    address: int,
    options_map: dict[int, str],
    *,
    shift: int = 0,
    mask: int = 0xFFFF,
    icon: str | None = None,
    enabled: bool = True,
    enabled_fn=None,
    category: EntityCategory | None = None,
    translation_key: str | None = None,
) -> MideaSelectDescription:
    return MideaSelectDescription(
        key=key,
        name=name,
        address=address,
        options_map=options_map,
        options=list(options_map.values()),
        shift=shift,
        mask=mask,
        icon=icon,
        entity_registry_enabled_default=enabled,
        enabled_fn=enabled_fn,
        entity_category=category,
        translation_key=translation_key,
    )


SELECTS: tuple[MideaSelectDescription, ...] = (
    _sel("mode", "Mode", REG_MODE, MODE_NAMES, icon="mdi:sun-snowflake-variant", translation_key="mode"),
    _sel("silent_level", "Silent mode level", REG_SILENT_LEVEL, SILENT_LEVEL_NAMES, icon="mdi:volume-low", translation_key="silent_level"),
    _sel("curve_zone1", "Climate curve zone 1", REG_CURVE_ZONE1, CURVE_NAMES, icon="mdi:chart-line", category=CONFIG),
    _sel("curve_zone2", "Climate curve zone 2", REG_CURVE_ZONE2, CURVE_NAMES, icon="mdi:chart-line", category=CONFIG, enabled_fn=lambda c: c.has_zone2),
    _sel("forced_dhw", "Forced DHW", REG_FORCED_DHW, FORCED_NAMES, icon="mdi:water-boiler", enabled_fn=lambda c: c.has_dhw, translation_key="forced"),
    _sel("forced_tbh", "Forced TBH", REG_FORCED_TBH, FORCED_NAMES, icon="mdi:water-boiler", enabled_fn=lambda c: c.has_tbh, translation_key="forced"),
    _sel("forced_ibh", "Forced IBH", REG_FORCED_IBH, FORCED_NAMES, icon="mdi:radiator", enabled_fn=lambda c: c.has_ibh, translation_key="forced"),
    _sel("emission_zone1_heating", "Zone 1 heating emitter", REG_EMISSION_TYPE, EMISSION_NAMES, shift=0, mask=0xF, icon="mdi:radiator", category=CONFIG, translation_key="emission"),
    _sel("emission_zone2_heating", "Zone 2 heating emitter", REG_EMISSION_TYPE, EMISSION_NAMES, shift=4, mask=0xF, icon="mdi:radiator", category=CONFIG, enabled_fn=lambda c: c.has_zone2, translation_key="emission"),
    _sel("emission_zone1_cooling", "Zone 1 cooling emitter", REG_EMISSION_TYPE, EMISSION_NAMES, shift=8, mask=0xF, icon="mdi:snowflake", category=CONFIG, enabled_fn=lambda c: c.cooling_enabled, translation_key="emission"),
    _sel("emission_zone2_cooling", "Zone 2 cooling emitter", REG_EMISSION_TYPE, EMISSION_NAMES, shift=12, mask=0xF, icon="mdi:snowflake", category=CONFIG, enabled_fn=lambda c: c.has_zone2 and c.cooling_enabled, translation_key="emission"),
    _sel("solar_function", "Solar function", REG_SOLAR, SOLAR_FUNCTION_NAMES, shift=0, mask=0xFF, icon="mdi:solar-power", category=CONFIG, enabled_fn=lambda c: c.has_solar, translation_key="solar_function"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MideaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create the selects."""
    coordinator = entry.runtime_data
    async_add_entities(MideaSelect(coordinator, desc) for desc in SELECTS)


class MideaSelect(MideaEntity, SelectEntity):
    """An enumerated register field."""

    entity_description: MideaSelectDescription

    @property
    def current_option(self) -> str | None:
        desc = self.entity_description
        assert desc.address is not None
        raw = self.coordinator.raw(desc.address)
        if raw is None:
            return None
        return desc.options_map.get((raw >> desc.shift) & desc.mask)

    async def async_select_option(self, option: str) -> None:
        desc = self.entity_description
        assert desc.address is not None
        value = next(k for k, v in desc.options_map.items() if v == option)
        if desc.mask == 0xFFFF and desc.shift == 0:
            await self.coordinator.async_write_register(desc.address, value)
        else:
            await self.coordinator.async_write_field(
                desc.address, desc.shift, desc.mask, value
            )
