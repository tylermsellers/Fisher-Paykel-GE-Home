"""Offline unit tests for device API mapping and model quirks (#497)."""

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from gehomesdk import (
    DishDrawerController,
    DishDrawerModifier,
    DishDrawerProgram,
    ErdApplianceType,
    ErdBrand,
    ErdCode,
    ErdCodeType,
    ErdUserSetting,
    UserSetting,
)
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.ge_home.devices import (
    DishwasherApi,
    DualDishwasherApi,
    get_appliance_api_type,
)
from custom_components.ge_home.entities import GeDishDrawerRunStateSensor
from custom_components.ge_home.entities.dishwasher.ge_dishdrawer_controls import (
    GeDishDrawerSaveButton,
    GeDishDrawerSelect,
)


def _make_fp_dishwasher_api(model_number: str = "DDS196US") -> DishwasherApi:
    erd_values: dict[ErdCodeType, object] = {
        ErdCode.MODEL_NUMBER: model_number,
        ErdCode.SERIAL_NUMBER: "SN12345",
        ErdCode.BRAND: ErdBrand.FISHER_PAYKEL,
    }

    def _translate(code: ErdCodeType) -> ErdCodeType:
        return code

    def _get_value(code: ErdCodeType) -> object:
        return erd_values[code]

    appliance = MagicMock()
    appliance.available = True
    appliance.initialized = True
    appliance.mac_addr = "AA:BB:CC:DD:EE:FF"
    appliance.translate_erd_code.side_effect = _translate
    appliance.get_erd_value.side_effect = _get_value

    coordinator = MagicMock()
    coordinator.online = True
    coordinator.device_identifier_mode = "mac_or_serial"
    coordinator.use_legacy_naming = False
    return DishwasherApi(coordinator, appliance)


class TestDualDishwasherSingleDrawerQuirk(unittest.TestCase):
    """Tests for routing DDS* Single DishDrawers to DishwasherApi (#497)."""

    def test_dds_model_routes_dual_dishwasher_to_single_dishwasher_api(self) -> None:
        self.assertIs(
            DishwasherApi,
            get_appliance_api_type(
                ErdApplianceType.DUAL_DISH_WASHER, model_number="DDS196US"
            ),
        )
        self.assertIs(
            DishwasherApi,
            get_appliance_api_type(
                ErdApplianceType.DUAL_DISH_WASHER, model_number="dds196us"
            ),
        )

    def test_double_dishdrawer_and_unknown_model_stay_dual(self) -> None:
        self.assertIs(
            DualDishwasherApi,
            get_appliance_api_type(
                ErdApplianceType.DUAL_DISH_WASHER,
                model_number="DD24DTX6PX1",
                known_properties={
                    ErdCode.DISHWASHER_CYCLE_STATE,
                    ErdCode.DISHWASHER_UPPER_CYCLE_STATE,
                },
            ),
        )
        self.assertIs(
            DualDishwasherApi,
            get_appliance_api_type(ErdApplianceType.DUAL_DISH_WASHER),
        )

    def test_capability_routes_single_drawer_without_upper_erds(self) -> None:
        self.assertIs(
            DishwasherApi,
            get_appliance_api_type(
                ErdApplianceType.DUAL_DISH_WASHER,
                model_number="AATD",
                known_properties={
                    ErdCode.DISHWASHER_CYCLE_STATE,
                    ErdCode.DISHWASHER_USER_SETTING,
                },
            ),
        )

    def test_dual_dishwasher_retains_both_fp_run_state_sensors(self) -> None:
        api = _make_fp_dishwasher_api("DD24DTX6PX1")
        dual_api = DualDishwasherApi(api.coordinator, api.appliance)
        run_state_sensors = [
            e
            for e in dual_api.get_all_entities()
            if isinstance(e, GeDishDrawerRunStateSensor)
        ]
        self.assertEqual(2, len(run_state_sensors))

    def test_fp_single_dishwasher_uses_run_state_sensor(self) -> None:
        api = _make_fp_dishwasher_api("DDS196US")
        entities = api.get_all_entities()
        run_state_sensors = [
            e for e in entities if isinstance(e, GeDishDrawerRunStateSensor)
        ]
        self.assertEqual(1, len(run_state_sensors))
        self.assertEqual(SensorDeviceClass.ENUM, run_state_sensors[0].device_class)
        self.assertEqual(
            ["Idle", "Running", "Paused", "Cycle Ending"],
            run_state_sensors[0].options,
        )


class TestDishDrawerControls(unittest.IsolatedAsyncioTestCase):
    """Controls are confined to the observed model and available registers."""

    def make_api(self, model: str, known: set[ErdCodeType]) -> DualDishwasherApi:
        api = _make_fp_dishwasher_api(model)
        api.appliance.known_properties = known
        get_value = api.appliance.get_erd_value.side_effect
        api.appliance.get_erd_value.side_effect = lambda code: (
            ErdUserSetting(wifi_enabled=UserSetting.ENABLE)
            if code in (ErdCode.DISHWASHER_USER_SETTING, ErdCode.DISHWASHER_UPPER_USER_SETTING)
            and code in known else 0 if code in known else get_value(code)
        )
        return DualDishwasherApi(api.coordinator, api.appliance)

    def test_model_and_register_scope(self) -> None:
        known = {
            ErdCode.DISHWASHER_UPPER_USER_SETTING, ErdCode.DISHWASHER_UPPER_UNKNOWN_3222,
            ErdCode.DISHWASHER_USER_SETTING, ErdCode.DISHWASHER_UNKNOWN_3086,
        }
        api = self.make_api("DDD195US", known)
        controls = [
            entity for entity in api.get_all_entities()
            if isinstance(entity, (GeDishDrawerSelect, GeDishDrawerSaveButton))
        ]
        self.assertEqual(8, len(controls))
        self.assertEqual(8, len({entity.unique_id for entity in controls}))
        self.assertEqual(4, sum("_upper_" in entity.unique_id for entity in controls))
        self.assertEqual(4, sum("_lower_" in entity.unique_id for entity in controls))
        self.assertFalse(any(
            isinstance(entity, (GeDishDrawerSelect, GeDishDrawerSaveButton))
            for entity in self.make_api("DDD196US", known).get_all_entities()
        ))
        controls = [
            entity for entity in self.make_api("DDD195US", set()).get_all_entities()
            if isinstance(entity, (GeDishDrawerSelect, GeDishDrawerSaveButton))
        ]
        self.assertEqual([], controls)
        lower_only: set[ErdCodeType] = {
            ErdCode.DISHWASHER_USER_SETTING, ErdCode.DISHWASHER_UNKNOWN_3086,
        }
        controls = [
            entity for entity in self.make_api("DDD195US", lower_only).get_all_entities()
            if isinstance(entity, (GeDishDrawerSelect, GeDishDrawerSaveButton))
        ]
        self.assertEqual(4, len(controls))
        self.assertTrue(all("_lower_" in entity.unique_id for entity in controls))
        controls = [
            entity for entity in self.make_api(
                "DDD195US", {ErdCode.DISHWASHER_USER_SETTING}
            ).get_all_entities()
            if isinstance(entity, (GeDishDrawerSelect, GeDishDrawerSaveButton))
        ]
        self.assertEqual([], controls)

    async def test_lower_controls_stage_independently_and_require_lower_remote(self) -> None:
        api = self.make_api("DDD195US", {
            ErdCode.DISHWASHER_USER_SETTING, ErdCode.DISHWASHER_UNKNOWN_3086,
            ErdCode.DISHWASHER_UPPER_USER_SETTING, ErdCode.DISHWASHER_UPPER_UNKNOWN_3222,
        })
        entities = api.get_all_entities()
        selects = {
            field: next(
                entity for entity in entities
                if isinstance(entity, GeDishDrawerSelect)
                and entity.unique_id.endswith(f"_lower_{field}")
            )
            for field in ("program", "modifier", "delay")
        }
        lower_save = next(
            entity for entity in entities
            if isinstance(entity, GeDishDrawerSaveButton) and "_lower_" in entity.unique_id
        )
        upper_save = next(
            entity for entity in entities
            if isinstance(entity, GeDishDrawerSaveButton) and "_upper_" in entity.unique_id
        )

        def lower_remote_off(code: ErdCodeType) -> ErdUserSetting:
            return ErdUserSetting(
                wifi_enabled=UserSetting.DISABLE if code == ErdCode.DISHWASHER_USER_SETTING
                else UserSetting.ENABLE
            )

        with patch.object(DishDrawerController, "apply", new_callable=AsyncMock) as apply:
            await selects["program"].async_select_option("Medium")
            await selects["modifier"].async_select_option("Extra Dry")
            await selects["delay"].async_select_option("1 hour")
            self.assertTrue(lower_save.available)
            self.assertFalse(upper_save.available)
            with patch.object(api.appliance, "get_erd_value", side_effect=lower_remote_off):
                with self.assertRaises(ServiceValidationError):
                    await lower_save.async_press()
            apply.assert_not_awaited()
            self.assertFalse(lower_save.available)
            await selects["program"].async_select_option("Medium")
            await selects["modifier"].async_select_option("Extra Dry")
            await selects["delay"].async_select_option("1 hour")
            await lower_save.async_press()
            apply.assert_awaited_once_with(
                DishDrawerProgram.MEDIUM, DishDrawerModifier.EXTRA_DRY, 1
            )

    async def test_selects_stage_without_writes_and_save_requires_all_fields(self) -> None:
        api = self.make_api("DDD195US", {
            ErdCode.DISHWASHER_UPPER_USER_SETTING, ErdCode.DISHWASHER_UPPER_UNKNOWN_3222,
        })
        entities = api.get_all_entities()
        selects = {
            entity._field: entity for entity in entities if isinstance(entity, GeDishDrawerSelect)
        }
        save = next(entity for entity in entities if isinstance(entity, GeDishDrawerSaveButton))
        program, modifier, delay = selects["program"], selects["modifier"], selects["delay"]
        save._stage.controller.apply = AsyncMock()
        self.assertFalse(save.available)
        with self.assertRaises(ServiceValidationError):
            await save.async_press()
        await program.async_select_option("Medium")
        await modifier.async_select_option("Extra Dry")
        self.assertFalse(save.available)
        await delay.async_select_option("1 hour")
        self.assertTrue(save.available)
        save._stage.controller.apply.assert_not_awaited()
        await save.async_press()
        save._stage.controller.apply.assert_awaited_once_with(
            DishDrawerProgram.MEDIUM, DishDrawerModifier.EXTRA_DRY, 1
        )
        self.assertFalse(save.available)
        with self.assertRaises(ServiceValidationError):
            await program.async_select_option("Unsupported")

    async def test_cycle_options_are_scoped_and_revalidated_for_both_drawers(self) -> None:
        api = self.make_api("DDD195US", {
            ErdCode.DISHWASHER_USER_SETTING, ErdCode.DISHWASHER_UNKNOWN_3086,
            ErdCode.DISHWASHER_UPPER_USER_SETTING, ErdCode.DISHWASHER_UPPER_UNKNOWN_3222,
        })
        entities = api.get_all_entities()
        matrix = {
            "Heavy": ["None", "Quick", "Sanitize", "Extra Dry"],
            "Medium": ["None", "Quick", "Sanitize", "Extra Dry"],
            "Eco": ["None"],
            "Fast": ["None", "Extra Dry"],
            "Delicate": ["None", "Quick", "Extra Dry"],
            "Rinse": ["None"],
        }
        for drawer in ("upper", "lower"):
            selects = {
                field: next(
                    entity for entity in entities
                    if isinstance(entity, GeDishDrawerSelect)
                    and entity.unique_id.endswith(f"_{drawer}_{field}")
                )
                for field in ("program", "modifier", "delay")
            }
            save = next(
                entity for entity in entities
                if isinstance(entity, GeDishDrawerSaveButton)
                and entity.unique_id.endswith(f"_{drawer}_save_settings")
            )
            program, modifier, delay = selects["program"], selects["modifier"], selects["delay"]
            self.assertEqual(list(matrix), program.options)
            self.assertEqual(["None"], modifier.options)
            for name, options in matrix.items():
                with self.subTest(drawer=drawer, program=name):
                    await program.async_select_option(name)
                    self.assertEqual(options, modifier.options)
                    for option in ("None", "Quick", "Sanitize", "Extra Dry"):
                        if option in options:
                            await modifier.async_select_option(option)
                        else:
                            with self.assertRaises(ServiceValidationError):
                                await modifier.async_select_option(option)
            await program.async_select_option("Heavy")
            await modifier.async_select_option("Sanitize")
            await delay.async_select_option("No delay")
            self.assertTrue(save.available)
            await program.async_select_option("Eco")
            self.assertIsNone(modifier.current_option)
            self.assertFalse(save.available)

            save._stage.modifier = DishDrawerModifier.SANITIZE  # pyright: ignore[reportPrivateUsage]
            with patch.object(DishDrawerController, "apply", new_callable=AsyncMock) as apply:
                self.assertFalse(save.available)
                with self.assertRaises(ServiceValidationError):
                    await save.async_press()
                apply.assert_not_awaited()

    async def test_twelve_hour_delay_is_staged_and_sent_on_save(self) -> None:
        api = self.make_api("DDD195US", {
            ErdCode.DISHWASHER_UPPER_USER_SETTING, ErdCode.DISHWASHER_UPPER_UNKNOWN_3222,
        })
        entities = api.get_all_entities()
        selects = {
            field: next(
                entity for entity in entities
                if isinstance(entity, GeDishDrawerSelect)
                and entity.unique_id.endswith(f"_upper_{field}")
            )
            for field in ("program", "modifier", "delay")
        }
        save = next(entity for entity in entities if isinstance(entity, GeDishDrawerSaveButton))
        with patch.object(DishDrawerController, "apply", new_callable=AsyncMock) as apply:
            await selects["program"].async_select_option("Medium")
            await selects["modifier"].async_select_option("Extra Dry")
            await selects["delay"].async_select_option("12 hours")
            apply.assert_not_awaited()
            await save.async_press()
            apply.assert_awaited_once_with(
                DishDrawerProgram.MEDIUM, DishDrawerModifier.EXTRA_DRY, 12
            )
        self.assertNotIn("13 hours", selects["delay"].options)

    async def test_remote_off_blocks_selection_and_save(self) -> None:
        api = self.make_api("DDD195US", {
            ErdCode.DISHWASHER_UPPER_USER_SETTING, ErdCode.DISHWASHER_UPPER_UNKNOWN_3222,
        })
        entities = api.get_all_entities()
        select = next(entity for entity in entities if isinstance(entity, GeDishDrawerSelect))
        save = next(entity for entity in entities if isinstance(entity, GeDishDrawerSaveButton))
        api.appliance.get_erd_value.return_value = ErdUserSetting(wifi_enabled=UserSetting.DISABLE)
        api.appliance.get_erd_value.side_effect = None
        self.assertFalse(select.available)
        self.assertFalse(save.available)
        with self.assertRaises(ServiceValidationError):
            await select.async_select_option("Heavy")
        with self.assertRaises(ServiceValidationError):
            await save.async_press()

    async def test_remote_disabling_clears_previous_selections(self) -> None:
        api = self.make_api("DDD195US", {
            ErdCode.DISHWASHER_UPPER_USER_SETTING, ErdCode.DISHWASHER_UPPER_UNKNOWN_3222,
        })
        entities = api.get_all_entities()
        select = next(entity for entity in entities if isinstance(entity, GeDishDrawerSelect))
        await select.async_select_option("Heavy")
        self.assertEqual("Heavy", select.current_option)
        api.appliance.get_erd_value.side_effect = None
        api.appliance.get_erd_value.return_value = ErdUserSetting(wifi_enabled=UserSetting.DISABLE)
        self.assertFalse(select.available)
        api.appliance.get_erd_value.return_value = ErdUserSetting(wifi_enabled=UserSetting.ENABLE)
        self.assertTrue(select.available)
        self.assertIsNone(select.current_option)

    async def test_partial_save_error_clears_staged_values(self) -> None:
        api = self.make_api("DDD195US", {
            ErdCode.DISHWASHER_UPPER_USER_SETTING, ErdCode.DISHWASHER_UPPER_UNKNOWN_3222,
        })
        entities = api.get_all_entities()
        selects = {
            entity._field: entity for entity in entities if isinstance(entity, GeDishDrawerSelect)
        }
        save = next(entity for entity in entities if isinstance(entity, GeDishDrawerSaveButton))
        await selects["program"].async_select_option("Heavy")
        await selects["modifier"].async_select_option("Sanitize")
        await selects["delay"].async_select_option("No delay")
        save._stage.controller.apply = AsyncMock(side_effect=RuntimeError("partially applied"))
        with self.assertRaisesRegex(HomeAssistantError, "partially applied"):
            await save.async_press()
        self.assertFalse(save.available)


if __name__ == "__main__":
    unittest.main()
