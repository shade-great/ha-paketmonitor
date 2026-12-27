"""Einrichtung über die Oberfläche."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CARRIERS,
    CONF_ARCHIVE_AFTER,
    CONF_ARCHIVE_DAYS,
    CONF_CARRIERS,
    CONF_EVENTS,
    CONF_FOLDER,
    CONF_INTERVAL,
    CONF_LOOKBACK,
    CONF_NOTIFY,
    CONF_SERVER,
    DEFAULT_ARCHIVE_AFTER,
    DEFAULT_ARCHIVE_DAYS,
    DEFAULT_EVENTS,
    DEFAULT_FOLDER,
    DEFAULT_INTERVAL,
    DEFAULT_LOOKBACK,
    DEFAULT_PORT,
    DOMAIN,
    IMAP_SERVERS,
    NOTIFY_EVENTS,
)
from .mailbox import CannotConnect, FolderNotFound, InvalidAuth, check_login

EMAIL = TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="off"))
SECRET = TextSelector(
    TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="new-password")
)


def _number(low: int, high: int) -> vol.All:
    return vol.All(
        NumberSelector(
            NumberSelectorConfig(
                min=low, max=high, mode=NumberSelectorMode.BOX
            )
        ),
        vol.Coerce(int),
    )


def _server_schema(server: str, port: int, folder: str) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_SERVER, default=server): TextSelector(),
            vol.Required(CONF_PORT, default=port): _number(1, 65535),
            vol.Required(CONF_FOLDER, default=folder): TextSelector(),
        }
    )


def _options_schema(hass: HomeAssistant, current: Mapping[str, Any]) -> vol.Schema:
    """Formular für Meldungen und Verhalten."""
    services = {
        name
        for name in hass.services.async_services_for_domain("notify")
        if name not in ("send_message", "persistent_notification")
    } | set(current.get(CONF_NOTIFY, []))
    return vol.Schema(
        {
            vol.Optional(CONF_NOTIFY, default=current.get(CONF_NOTIFY, [])): SelectSelector(
                SelectSelectorConfig(
                    options=[
                        SelectOptionDict(value=name, label=f"notify.{name}")
                        for name in sorted(services)
                    ],
                    multiple=True,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Optional(
                CONF_EVENTS, default=current.get(CONF_EVENTS, DEFAULT_EVENTS)
            ): SelectSelector(
                SelectSelectorConfig(
                    options=NOTIFY_EVENTS,
                    multiple=True,
                    mode=SelectSelectorMode.LIST,
                    translation_key=CONF_EVENTS,
                )
            ),
            vol.Required(
                CONF_CARRIERS, default=current.get(CONF_CARRIERS, list(CARRIERS))
            ): SelectSelector(
                SelectSelectorConfig(
                    options=[
                        SelectOptionDict(value=key, label=name)
                        for key, name in CARRIERS.items()
                    ],
                    multiple=True,
                    mode=SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Required(
                CONF_INTERVAL, default=current.get(CONF_INTERVAL, DEFAULT_INTERVAL)
            ): _number(2, 240),
            vol.Required(
                CONF_LOOKBACK, default=current.get(CONF_LOOKBACK, DEFAULT_LOOKBACK)
            ): _number(1, 60),
            vol.Required(
                CONF_ARCHIVE_AFTER,
                default=current.get(CONF_ARCHIVE_AFTER, DEFAULT_ARCHIVE_AFTER),
            ): _number(1, 30),
            vol.Required(
                CONF_ARCHIVE_DAYS,
                default=current.get(CONF_ARCHIVE_DAYS, DEFAULT_ARCHIVE_DAYS),
            ): _number(1, 365),
        }
    )


class PaketmonitorConfigFlow(ConfigFlow, domain=DOMAIN):
    """Fragt Postfach, Server und Meldungen ab."""

    VERSION = 1
    MINOR_VERSION = 2

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return PaketmonitorOptionsFlow()

    async def _async_check(self, data: Mapping[str, Any]) -> dict[str, str]:
        try:
            await self.hass.async_add_executor_job(
                check_login,
                data[CONF_SERVER],
                data[CONF_PORT],
                data[CONF_EMAIL],
                data[CONF_PASSWORD],
                data[CONF_FOLDER],
            )
        except InvalidAuth:
            return {"base": "invalid_auth"}
        except FolderNotFound:
            return {"base": "folder_not_found"}
        except CannotConnect:
            return {"base": "cannot_connect"}
        return {}

    @staticmethod
    def _password(value: str, server: str) -> str:
        """Google zeigt App-Passwörter mit Leerzeichen an, die nicht dazugehören."""
        return "".join(value.split()) if server == "imap.gmail.com" else value

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Schritt 1: E-Mail-Adresse und Passwort."""
        errors: dict[str, str] = {}
        if user_input is not None:
            email = user_input[CONF_EMAIL].strip()
            local, _, domain = email.rpartition("@")
            if not local or "." not in domain:
                errors[CONF_EMAIL] = "invalid_email"
            else:
                await self.async_set_unique_id(email.lower())
                self._abort_if_unique_id_configured()
                server = IMAP_SERVERS.get(domain.lower())
                self._data = {
                    CONF_EMAIL: email,
                    CONF_PASSWORD: self._password(user_input[CONF_PASSWORD], server or ""),
                    CONF_SERVER: server or f"imap.{domain.lower()}",
                    CONF_PORT: DEFAULT_PORT,
                    CONF_FOLDER: DEFAULT_FOLDER,
                }
                if server is None:
                    return await self.async_step_server()
                errors = await self._async_check(self._data)
                if not errors:
                    return await self.async_step_options()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {vol.Required(CONF_EMAIL): EMAIL, vol.Required(CONF_PASSWORD): SECRET}
                ),
                {CONF_EMAIL: (user_input or {}).get(CONF_EMAIL)},
            ),
            errors=errors,
        )

    async def async_step_server(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Schritt 1b: nur bei unbekanntem Anbieter."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._data.update(user_input)
            errors = await self._async_check(self._data)
            if not errors:
                return await self.async_step_options()
            if errors["base"] == "invalid_auth":
                self._data.pop(CONF_PASSWORD)
                return self.async_show_form(
                    step_id="user",
                    data_schema=self.add_suggested_values_to_schema(
                        vol.Schema(
                            {
                                vol.Required(CONF_EMAIL): EMAIL,
                                vol.Required(CONF_PASSWORD): SECRET,
                            }
                        ),
                        {CONF_EMAIL: self._data[CONF_EMAIL]},
                    ),
                    errors=errors,
                )
        return self.async_show_form(
            step_id="server",
            data_schema=_server_schema(
                self._data[CONF_SERVER], self._data[CONF_PORT], self._data[CONF_FOLDER]
            ),
            errors=errors,
        )

    async def async_step_options(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Schritt 2: Meldungen und Verhalten."""
        if user_input is not None:
            return self.async_create_entry(
                title=self._data[CONF_EMAIL], data=self._data, options=user_input
            )
        return self.async_show_form(
            step_id="options", data_schema=_options_schema(self.hass, {})
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Passwort wurde abgelehnt."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Fragt nur das neue Passwort ab."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            password = self._password(user_input[CONF_PASSWORD], entry.data[CONF_SERVER])
            errors = await self._async_check({**entry.data, CONF_PASSWORD: password})
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: password}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): SECRET}),
            description_placeholders={"email": entry.data[CONF_EMAIL]},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ändert Server, Port, Ordner oder Passwort."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            new = {**entry.data, **user_input}
            if user_input.get(CONF_PASSWORD):
                new[CONF_PASSWORD] = self._password(
                    user_input[CONF_PASSWORD], new[CONF_SERVER]
                )
            else:
                new[CONF_PASSWORD] = entry.data[CONF_PASSWORD]
            errors = await self._async_check(new)
            if not errors:
                return self.async_update_reload_and_abort(entry, data=new)
        schema = _server_schema(
            entry.data[CONF_SERVER], entry.data[CONF_PORT], entry.data[CONF_FOLDER]
        ).extend({vol.Optional(CONF_PASSWORD): SECRET})
        return self.async_show_form(
            step_id="reconfigure", data_schema=schema, errors=errors
        )


class PaketmonitorOptionsFlow(OptionsFlow):
    """Nachträgliche Änderung über „Konfigurieren“."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Zeigt dasselbe Formular wie bei der Einrichtung."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=_options_schema(self.hass, self.config_entry.options),
        )
