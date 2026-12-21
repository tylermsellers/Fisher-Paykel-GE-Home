"""Remote-gated staged controls for DDD195US DishDrawers."""

from typing import Any

from gehomesdk import (
    DishDrawer,
    DishDrawerController,
    DishDrawerModifier,
    DishDrawerProgram,
    UserSetting,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity import Entity
from propcache.api import cached_property

from ...const import DOMAIN
from ...protocols import ApplianceApiProtocol
from ..common.ge_erd_button import GeErdButton
from ..common.ge_erd_select import GeErdSelect
from ..common.options_converter import OptionsConverter

_PROGRAMS = {
    "Heavy": DishDrawerProgram.HEAVY,
    "Medium": DishDrawerProgram.MEDIUM,
    "Eco": DishDrawerProgram.ECO,
    "Fast": DishDrawerProgram.FAST,
    "Delicate": DishDrawerProgram.DELICATE,
    "Rinse": DishDrawerProgram.RINSE,
}
_MODIFIERS = {
    "None": DishDrawerModifier.NONE,
    "Quick": DishDrawerModifier.QUICK,
    "Sanitize": DishDrawerModifier.SANITIZE,
    "Extra Dry": DishDrawerModifier.EXTRA_DRY,
}
_ALL_MODIFIERS = frozenset(_MODIFIERS.values())
_NO_MODIFIER = frozenset({DishDrawerModifier.NONE})
# DDD195US compatibility was supplied by the appliance owner.
_COMPATIBLE_MODIFIERS = {
    DishDrawerProgram.HEAVY: _ALL_MODIFIERS,
    DishDrawerProgram.MEDIUM: _ALL_MODIFIERS,
    DishDrawerProgram.ECO: _NO_MODIFIER,
    DishDrawerProgram.FAST: frozenset({DishDrawerModifier.NONE, DishDrawerModifier.EXTRA_DRY}),
    DishDrawerProgram.DELICATE: frozenset(
        {DishDrawerModifier.NONE, DishDrawerModifier.QUICK, DishDrawerModifier.EXTRA_DRY}
    ),
    DishDrawerProgram.RINSE: _NO_MODIFIER,
}
_DELAYS = {"No delay": 0, "1 hour": 1, **{f"{hours} hours": hours for hours in range(2, 13)}}


class _Options(OptionsConverter):
    def __init__(self, values: dict[str, Any]) -> None:
        self._values = values

    @property
    def options(self) -> list[str]:
        return list(self._values)

    def from_option_string(self, value: str) -> Any:
        return self._values[value]

    def to_option_string(self, value: Any) -> str | None:
        return next((name for name, item in self._values.items() if item == value), None)


class DishDrawerStage:
    """Keep selections transient until an explicit Save."""

    def __init__(self, api: ApplianceApiProtocol, drawer: DishDrawer) -> None:
        self.api = api
        self.drawer = drawer
        self.controller = DishDrawerController(api.appliance, drawer)
        self.program: DishDrawerProgram | None = None
        self.modifier: DishDrawerModifier | None = None
        self.delay: int | None = None
        self.busy = False
        self.entities: list[GeDishDrawerSelect | GeDishDrawerSaveButton] = []

    @property
    def remote_enabled(self) -> bool:
        try:
            setting = self.api.appliance.get_erd_value(self.controller.setting_code)
        except KeyError:
            return False
        return getattr(setting, "wifi_enabled", None) == UserSetting.ENABLE

    @property
    def available(self) -> bool:
        if not self.remote_enabled:
            self.clear()
            return False
        return self.api.available and not self.busy

    @property
    def complete(self) -> bool:
        return (
            self.program is not None
            and self.modifier in _COMPATIBLE_MODIFIERS[self.program]
            and self.delay is not None
        )

    def clear(self) -> None:
        self.program = None
        self.modifier = None
        self.delay = None

    def notify(self) -> None:
        for entity in self.entities:
            if entity.added:
                entity.async_write_ha_state()


class GeDishDrawerSelect(GeErdSelect):
    """Stage a single selection without writing to the appliance."""

    def __init__(self, stage: DishDrawerStage, field: str, values: dict[str, Any]) -> None:
        self._stage = stage
        self._field = field
        self._key = f"{stage.drawer.value}_{field}"
        super().__init__(
            stage.api, stage.controller.setting_code, _Options(values),
            erd_override=self._key,
        )
        stage.entities.append(self)

    @cached_property
    def unique_id(self) -> str:
        return f"{DOMAIN}_{self.entity_identifier}_{self._key}"

    @property
    def available(self) -> bool:
        return self._stage.available

    @property
    def current_option(self) -> str | None:
        return self._converter.to_option_string(getattr(self._stage, self._field))

    @property
    def options(self) -> list[str]:  # pyright: ignore[reportIncompatibleVariableOverride]
        if self._field == "modifier":
            program = self._stage.program
            allowed = _COMPATIBLE_MODIFIERS[program] if program is not None else _NO_MODIFIER
            return [name for name, value in _MODIFIERS.items() if value in allowed]
        return self._converter.options

    async def async_select_option(self, option: str) -> None:
        if not self.available:
            raise ServiceValidationError("Enable Remote on this drawer before selecting settings")
        if option not in self.options:
            raise ServiceValidationError(f"Unsupported option {option!r}")
        setattr(self._stage, self._field, self._converter.from_option_string(option))
        if self._field == "program":
            program = self._stage.program
            if program is None or self._stage.modifier not in _COMPATIBLE_MODIFIERS[program]:
                self._stage.modifier = None
        self._stage.notify()


class GeDishDrawerSaveButton(GeErdButton):
    """Apply all staged selections in a single explicit user action."""

    def __init__(self, stage: DishDrawerStage) -> None:
        self._stage = stage
        self._key = f"{stage.drawer.value}_save_settings"
        super().__init__(stage.api, stage.controller.setting_code, erd_override=self._key)
        stage.entities.append(self)

    @cached_property
    def unique_id(self) -> str:
        return f"{DOMAIN}_{self.entity_identifier}_{self._key}"

    @property
    def available(self) -> bool:
        return self._stage.available and self._stage.complete

    async def async_press(self) -> None:
        stage = self._stage
        if not stage.available:
            raise ServiceValidationError("Enable Remote on this drawer before saving")
        program, modifier, delay = stage.program, stage.modifier, stage.delay
        if (
            program is None
            or modifier is None
            or modifier not in _COMPATIBLE_MODIFIERS[program]
            or delay is None
        ):
            raise ServiceValidationError("Select a compatible program, modifier, and delay")
        stage.busy = True
        stage.notify()
        stage.controller.appliance = self.appliance
        try:
            await stage.controller.apply(program, modifier, delay)
        except (RuntimeError, ValueError, TypeError, TimeoutError, ConnectionError) as err:
            raise HomeAssistantError(str(err)) from err
        finally:
            stage.clear()
            stage.busy = False
            stage.notify()


def build_dishdrawer_controls(api: ApplianceApiProtocol, drawer: DishDrawer) -> list[Entity]:
    """Build the complete staged controls for one drawer."""
    stage = DishDrawerStage(api, drawer)
    return [
        GeDishDrawerSelect(stage, "program", _PROGRAMS),
        GeDishDrawerSelect(stage, "modifier", _MODIFIERS),
        GeDishDrawerSelect(stage, "delay", _DELAYS),
        GeDishDrawerSaveButton(stage),
    ]
