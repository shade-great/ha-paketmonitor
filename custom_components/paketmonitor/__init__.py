"""Paketmonitor: Versandstatus aus einem Mailpostfach."""

from __future__ import annotations

from pathlib import Path

import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import CONF_CARRIERS, DOMAIN
from .coordinator import PaketmonitorConfigEntry, PaketmonitorCoordinator, storage

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CALENDAR,
    Platform.EVENT,
    Platform.SENSOR,
]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Stellt die Dashboard-Karte bereit und registriert die Aktion."""
    # Die Karte kommt mit der Integration, eine Lovelace-Ressource ist nicht nötig
    integration = await async_get_integration(hass, DOMAIN)
    url = f"/{DOMAIN}/paketmonitor-card.js"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(url, str(Path(__file__).parent / "www" / "paketmonitor-card.js"), False)]
    )
    add_extra_js_url(hass, f"{url}?v={integration.version}")

    async def remove(call: ServiceCall) -> None:
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            if await entry.runtime_data.async_remove_parcel(call.data["id"]):
                return
        raise ServiceValidationError(f"Kein Paket mit der ID {call.data['id']} gefunden")

    hass.services.async_register(
        DOMAIN, "paket_entfernen", remove, vol.Schema({vol.Required("id"): cv.string})
    )
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: PaketmonitorConfigEntry) -> bool:
    """Schaltet Online-Shops bei bestehenden Einträgen frei (neu in 1.2)."""
    if entry.version == 1 and entry.minor_version < 2:
        options = dict(entry.options)
        if CONF_CARRIERS in options and "shop" not in options[CONF_CARRIERS]:
            options[CONF_CARRIERS] = [*options[CONF_CARRIERS], "shop"]
        hass.config_entries.async_update_entry(entry, options=options, minor_version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: PaketmonitorConfigEntry) -> bool:
    """Richtet ein Postfach ein."""
    coordinator = PaketmonitorCoordinator(hass, entry)
    await coordinator.async_load()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Der Abruf läuft im Hintergrund, damit Home Assistant nie auf das Postfach wartet
    entry.async_create_background_task(
        hass, coordinator.async_refresh(), f"{DOMAIN} erster Abruf"
    )
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: PaketmonitorConfigEntry) -> None:
    """Übernimmt geänderte Einstellungen."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: PaketmonitorConfigEntry) -> bool:
    """Entlädt ein Postfach."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: PaketmonitorConfigEntry) -> None:
    """Löscht die gespeicherte Paketliste mit der Integration."""
    await storage(hass, entry.entry_id).async_remove()
