"""Config flow for the Yochananof integration."""

from __future__ import annotations

from collections.abc import Mapping
import logging
import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import YochananofAPI, YochananofAuthError, YochananofConnectionError, YochananofError
from .const import CONF_PHONE, CONF_TOKEN, CONF_TOKEN_TYPE, DOMAIN

_LOGGER = logging.getLogger(__name__)

CONF_OTP = "otp"


def _normalize_phone(raw: str) -> str:
    """Strip spaces, dashes, and parentheses from a phone number."""
    return re.sub(r"[\s\-()]+", "", raw.strip())


class YochananofConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Yochananof."""

    VERSION = 1

    def __init__(self) -> None:
        self._phone: str | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1: ask for phone number and send SMS OTP."""
        errors: dict[str, str] = {}

        if user_input is not None:
            phone = _normalize_phone(user_input[CONF_PHONE])
            await self.async_set_unique_id(phone)
            self._abort_if_unique_id_configured()

            api = YochananofAPI(async_get_clientsession(self.hass))
            try:
                await api.async_send_otp(phone)
            except YochananofConnectionError:
                errors["base"] = "cannot_connect"
            except YochananofError as err:
                _LOGGER.warning("Failed to send Yochananof OTP: %s", err)
                errors["base"] = "otp_send_failed"
            except Exception:
                _LOGGER.exception("Unexpected error sending Yochananof OTP")
                errors["base"] = "unknown"
            else:
                self._phone = phone
                return await self.async_step_otp()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_PHONE): str}),
            errors=errors,
        )

    async def async_step_otp(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: verify the SMS OTP and create the config entry."""
        assert self._phone is not None
        errors: dict[str, str] = {}

        if user_input is not None:
            otp = user_input[CONF_OTP].strip()
            api = YochananofAPI(async_get_clientsession(self.hass))
            try:
                token, token_type = await api.async_verify_otp(self._phone, otp)
            except YochananofAuthError:
                errors["base"] = "invalid_auth"
            except YochananofConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error verifying Yochananof OTP")
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(
                    title=f"Yochananof ({self._phone})",
                    data={
                        CONF_PHONE: self._phone,
                        CONF_TOKEN: token,
                        CONF_TOKEN_TYPE: token_type,
                    },
                )

        return self.async_show_form(
            step_id="otp",
            data_schema=vol.Schema({vol.Required(CONF_OTP): str}),
            description_placeholders={"phone": self._phone},
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle re-authentication when the stored token expires."""
        self._phone = entry_data[CONF_PHONE]
        return await self.async_step_reauth_send_otp()

    async def async_step_reauth_send_otp(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask user to trigger a new SMS OTP for re-authentication."""
        assert self._phone is not None
        errors: dict[str, str] = {}

        if user_input is not None:
            api = YochananofAPI(async_get_clientsession(self.hass))
            try:
                await api.async_send_otp(self._phone)
            except YochananofConnectionError:
                errors["base"] = "cannot_connect"
            except YochananofError as err:
                _LOGGER.warning("Failed to send reauth OTP: %s", err)
                errors["base"] = "otp_send_failed"
            else:
                return await self.async_step_reauth_confirm()

        return self.async_show_form(
            step_id="reauth_send_otp",
            description_placeholders={"phone": self._phone},
            errors=errors,
        )

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Verify SMS OTP during re-authentication."""
        assert self._phone is not None
        errors: dict[str, str] = {}

        if user_input is not None:
            otp = user_input[CONF_OTP].strip()
            api = YochananofAPI(async_get_clientsession(self.hass))
            try:
                token, token_type = await api.async_verify_otp(self._phone, otp)
            except YochananofAuthError:
                errors["base"] = "invalid_auth"
            except YochananofConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error verifying reauth OTP")
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(),
                    data_updates={
                        CONF_TOKEN: token,
                        CONF_TOKEN_TYPE: token_type,
                    },
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_OTP): str}),
            description_placeholders={"phone": self._phone},
            errors=errors,
        )
