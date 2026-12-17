"""Sensors: three prices, regulation power and the time of the point they come from."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_PRICE_UNIT, DEFAULT_PRICE_UNIT, DOMAIN
from .coordinator import TennetConfigEntry, TennetCoordinator
from .logic import price, regulation_power


@dataclass(frozen=True, kw_only=True)
class TennetSensorDescription(SensorEntityDescription):
    value: Callable[[dict, str], Any]
    is_price: bool = False
    attributes: Callable[[dict], dict] | None = None


def _price_sensor(key: str) -> TennetSensorDescription:
    # No device class: HA does not allow monetary together with state_class measurement.
    return TennetSensorDescription(
        key=key,
        translation_key=key,
        state_class=SensorStateClass.MEASUREMENT,
        is_price=True,
        value=lambda d, unit: price(d[key], unit),
    )


SENSORS = (
    _price_sensor("mid_price"),
    _price_sensor("max_upward_price"),
    _price_sensor("min_downward_price"),
    TennetSensorDescription(
        key="regulation_power",
        translation_key="regulation_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.MEGA_WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value=lambda d, unit: regulation_power(d),
        attributes=lambda d: {"upward_mw": round(d["upward_mw"], 1), "downward_mw": round(d["downward_mw"], 1)},
    ),
    TennetSensorDescription(
        key="data_time",
        translation_key="data_time",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda d, unit: d["time"],
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: TennetConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    unit = entry.options.get(CONF_PRICE_UNIT, DEFAULT_PRICE_UNIT)
    async_add_entities(TennetSensor(coordinator, description, unit) for description in SENSORS)


class TennetSensor(CoordinatorEntity[TennetCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_attribution = "Data: TenneT TSO B.V. (api.tennet.eu)"
    entity_description: TennetSensorDescription

    def __init__(self, coordinator: TennetCoordinator, description: TennetSensorDescription, unit: str) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._unit = unit
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        if description.is_price:
            self._attr_native_unit_of_measurement = unit
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="TenneT imbalance",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://github.com/mwevromans/ha-tennet-imbalance",
        )

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.coordinator.data, self._unit)

    @property
    def extra_state_attributes(self) -> dict | None:
        attrs = self.entity_description.attributes
        return attrs(self.coordinator.data) if attrs else None
