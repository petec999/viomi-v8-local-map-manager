# SPDX-License-Identifier: Apache-2.0
# Adapted from the household Viomi implementation; upstream MIT notice in LICENSE.
"""Shared coordinator sensors."""
from homeassistant.components.sensor import SensorEntity,SensorDeviceClass
from homeassistant.const import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .const import DOMAIN

SENSORS=[
    ("battery_level","Battery","%",False),
    ("cleaning_time","Cleaning time","min",False),
    ("cleaned_area","Cleaned area","m²",False),
    ("water_grade","Water grade",None,False),
    ("bin_type","Bin type",None,False),
    ("cleaning_mode","Cleaning mode",None,False),
    ("mop_attached","Mop attached",None,False),
    ("mop_route","Mop route",None,False),
    ("repeat_cleaning","Repeat cleaning",None,False),
    ("voice_volume","Voice volume","%",False),
    ("charging","Charging",None,False),
    ("has_map","Has map",None,True),
    ("remember_map","Remember map",None,True),
    ("position_x","Map position X",None,True),
    ("position_y","Map position Y",None,True),
    ("position_heading","Map heading",None,True),
    ("firmware","Firmware",None,True),
    ("error_code","Error code",None,True),
    ("error_message","Error description",None,True),
    ("do_not_disturb","Do not disturb",None,False),
]
for key,name in (("main_brush","Main brush"),("side_brush","Side brush"),("filter","Filter"),("mop","Mop")):
    SENSORS.extend([(key+"_used",name+" used","h",True),
                    (key+"_left",name+" remaining","h",True),
                    (key+"_remaining_pct",name+" remaining percentage","%",True)])

async def async_setup_entry(hass,entry,async_add_entities):
    coordinator=hass.data[DOMAIN][entry.entry_id]
    async_add_entities([ViomiSensor(coordinator,*spec) for spec in SENSORS])

class ViomiSensor(CoordinatorEntity,SensorEntity):
    _attr_has_entity_name=True
    def __init__(self,coordinator,key,name,unit,diagnostic):
        super().__init__(coordinator)
        self.key=key
        self._attr_name=name
        self._attr_unique_id=coordinator.uid+"_"+key
        self._attr_device_info=coordinator.device_info
        self._attr_native_unit_of_measurement=unit
        self._attr_entity_category=EntityCategory.DIAGNOSTIC if diagnostic else None
        if key=="battery_level":
            self._attr_device_class=SensorDeviceClass.BATTERY

    @property
    def native_value(self):
        return self.coordinator.data.get(self.key)
