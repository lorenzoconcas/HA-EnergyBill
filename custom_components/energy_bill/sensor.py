"""Sensori di Energy Bill."""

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
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfEnergy, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import EnergyBillCoordinator


@dataclass(frozen=True, kw_only=True)
class BollettaSensorDescription(SensorEntityDescription):
    value: Callable[[dict[str, Any]], Any]
    attrs: Callable[[dict[str, Any]], dict[str, Any]] | None = None


SENSORS: tuple[BollettaSensorDescription, ...] = (
    BollettaSensorDescription(
        key="kwh_ciclo",
        translation_key="kwh_ciclo",
        name="Prelievo ciclo",
        icon="mdi:transmission-tower-import",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL,
        value=lambda d: d["kwh"],
        attrs=lambda d: {
            "inizio_ciclo": d["cycle_start"],
            "fine_ciclo": d["cycle_end"],
            "giorni_trascorsi": d["days_elapsed"],
            "giorni_rimanenti": d["days_remaining"],
            "fattore_calibrazione": d["calibration"],
            "kwh_previsti": d["kwh_forecast"],
            "kwh_anno_fornitura_precedenti": d["kwh_year_start"],
            "soglia_2200_superata": d["threshold_reached"],
        },
    ),
    BollettaSensorDescription(
        key="prezzo_energia",
        translation_key="prezzo_energia",
        name="Prezzo energia",
        icon="mdi:cash-clock",
        native_unit_of_measurement="€/kWh",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
        value=lambda d: d["price_kwh"],
        attrs=lambda d: {"pun_mensile_netto": d["pun"], "fonte_pun": d["pun_source"]},
    ),
    BollettaSensorDescription(
        key="energy_billta",
        translation_key="energy_billta",
        name="Bolletta stimata",
        icon="mdi:receipt-text",
        native_unit_of_measurement="EUR",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        value=lambda d: d["bill_so_far"]["total"],
        attrs=lambda d: {"dettaglio": d["bill_so_far"]},
    ),
    BollettaSensorDescription(
        key="bolletta_finale",
        translation_key="bolletta_finale",
        name="Bolletta finale stimata",
        icon="mdi:receipt-text-check",
        native_unit_of_measurement="EUR",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        value=lambda d: d["bill_forecast"]["total"],
        # La card legge tutto da qui
        attrs=lambda d: {"dettaglio": d["bill_forecast"], **d},
    ),
    BollettaSensorDescription(
        key="risparmio_fv",
        translation_key="risparmio_fv",
        name="Risparmio fotovoltaico",
        icon="mdi:solar-power-variant",
        native_unit_of_measurement="EUR",
        device_class=SensorDeviceClass.MONETARY,
        state_class=SensorStateClass.TOTAL,
        value=lambda d: d["solar_saving"],
        attrs=lambda d: {
            "kwh_solari": d["solar_kwh"],
            "percentuale_solare": d["solar_percent"],
            "consumo_totale_kwh": d["kwh_total"],
        },
    ),
    BollettaSensorDescription(
        key="giorni_residui",
        translation_key="giorni_residui",
        name="Giorni al termine ciclo",
        icon="mdi:calendar-clock",
        native_unit_of_measurement=UnitOfTime.DAYS,
        value=lambda d: round(d["days_remaining"]),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: EnergyBillCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(BollettaSensor(coordinator, desc) for desc in SENSORS)


class BollettaSensor(CoordinatorEntity[EnergyBillCoordinator], SensorEntity):
    entity_description: BollettaSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self, coordinator: EnergyBillCoordinator, desc: BollettaSensorDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = desc
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{desc.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            name="Energy Bill",
            manufacturer="Casa",
            entry_type=None,
        )

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs is None:
            return None
        return self.entity_description.attrs(self.coordinator.data)
