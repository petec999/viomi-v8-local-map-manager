# SPDX-License-Identifier: Apache-2.0
"""Home Assistant image entity for private native archive previews.

Polling reads a local file only. It never contacts or controls the robot.
"""
from pathlib import Path
import zipfile

from homeassistant.components.image import ImageEntity

from .const import DOMAIN
from . import native_preview, native_floors

async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([ViomiNativeArchiveImage(hass, coordinator),
                        ViomiSavedFloorImage(hass, coordinator)], update_before_add=True)

def load_image(config_dir, mac):
    metadata, cells, labels = native_preview.read_bundle(config_dir, mac, include_labels=True)
    return (metadata, native_preview.render_png(metadata, cells, labels),
            native_preview.content_crop(metadata, cells, labels))

class ViomiNativeArchiveImage(ImageEntity):
    _attr_has_entity_name = True
    _attr_name = "Native map archive (uncalibrated)"
    _attr_content_type = "image/png"
    _attr_should_poll = True
    _attr_available = False

    def __init__(self, hass, coordinator):
        super().__init__(hass)
        self._attr_unique_id = coordinator.uid + "_native_archive"
        self._attr_device_info = coordinator.device_info
        self._config_dir = Path(hass.config.path())
        self._mac = coordinator.mac
        self._metadata = None
        self._png = None
        self._crop = None
        self._refresh_status = None

    @property
    def extra_state_attributes(self):
        if self._metadata is None:
            return {"source": "native_archive", "snapshot_only": True,
                    "calibrated_navigation_image": False, "active_map_verified": False,
                    "preview_status": "missing_or_invalid",
                    **native_preview.refresh_attributes(self._refresh_status, None)}
        return {**native_preview.snapshot_attributes(self._metadata),
                "content_crop": self._crop, "crop_margin_percent": 5,
                **native_preview.refresh_attributes(self._refresh_status, self._metadata)}

    async def async_update(self):
        self._refresh_status = await self.hass.async_add_executor_job(
            native_preview.read_refresh_status, self._config_dir, self._mac)
        try:
            metadata, png, crop = await self.hass.async_add_executor_job(
                load_image, self._config_dir, self._mac)
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, zipfile.BadZipFile):
            # Never keep a stale image after a missing, malformed or foreign file.
            self._metadata = None
            self._png = None
            self._crop = None
            self._attr_image_last_updated = None
            self._attr_available = False
            return
        self._metadata = metadata
        self._png = png
        self._crop = crop
        self._attr_image_last_updated = native_preview.captured_at(metadata["captured_at"])
        self._attr_available = True

    async def async_image(self):
        return self._png if self.available else None


def load_saved_image(config_dir,mac,slot):
    metadata,cells,labels=native_floors.read_saved(config_dir,mac,slot)
    return (metadata,native_preview.render_png(metadata,cells,labels),
            native_preview.content_crop(metadata,cells,labels))

class ViomiSavedFloorImage(ViomiNativeArchiveImage):
    """Separate image that only displays the selected immutable floor."""
    _attr_name="Saved floor archive (uncalibrated)"

    def __init__(self,hass,coordinator):
        super().__init__(hass,coordinator)
        self._attr_unique_id=coordinator.uid+"_saved_floor_archive"
        self._view=native_floors.view_for(coordinator)
        self._loaded_generation=None

    def _clear(self):
        self._metadata=None
        self._png=None
        self._crop=None
        self._attr_image_last_updated=None
        self._attr_available=False
        self._loaded_generation=None

    @property
    def extra_state_attributes(self):
        # This viewer has no refresh-worker status: that refers to the other image.
        if self._metadata is None:
            return {"source":"native_archive","snapshot_only":True,
                    "calibrated_navigation_image":False,"active_map_verified":False,
                    "saved_floor_view":True,"selected_floor":self._view.selected,
                    "preview_status":"no_floor_selected" if self._view.selected==native_floors.NONE
                                     else "missing_or_invalid"}
        return {**native_preview.snapshot_attributes(self._metadata),
                "content_crop":self._crop,"crop_margin_percent":5,
                "saved_floor_view":True,"selected_floor":self._view.selected}

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(self._view.listen(self._selection_changed))
        # Catch a selection made between initial update and listener registration.
        if self._loaded_generation!=self._view.generation:
            self._selection_changed()

    def _selection_changed(self):
        # Clear synchronously before an async reload to avoid serving the old floor.
        self._clear()
        self.async_write_ha_state()
        self.async_schedule_update_ha_state(force_refresh=True)

    async def async_update(self):
        slot,generation=self._view.selected,self._view.generation
        if slot==native_floors.NONE:
            self._clear()
            return
        try:
            metadata,png,crop=await self.hass.async_add_executor_job(
                load_saved_image,self._config_dir,self._mac,slot)
        except native_floors.READ_ERRORS:
            if generation==self._view.generation:
                self._clear()
            return
        if generation!=self._view.generation:
            return
        self._metadata=metadata
        self._png=png
        self._crop=crop
        self._attr_image_last_updated=native_preview.captured_at(metadata["captured_at"])
        self._loaded_generation=generation
        self._attr_available=True

    async def async_image(self):
        if self._loaded_generation!=self._view.generation:
            return None
        return await super().async_image()
