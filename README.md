# Fisher-Paykel-GE-Home

This repository builds on [simbaja/ha_gehome](https://github.com/simbaja/ha_gehome).

The DDD195US controls cover both drawers. Enable Remote on the drawer, select a
program, a compatible modifier, and a delay (none or one to twelve hours), then
press Save. The available modifiers depend on the selected program:

| Program | Modifiers |
| --- | --- |
| Heavy | None, Quick, Sanitize, Extra Dry |
| Medium | None, Quick, Sanitize, Extra Dry |
| Eco | None |
| Fast | None, Extra Dry |
| Delicate | None, Quick, Extra Dry |
| Rinse | None |

This compatibility matrix was supplied by the DDD195US owner. Register
encodings are based on [@r888888888's DDD196US research](https://github.com/simbaja/ha_gehome/pull/544)
and do not independently establish every DDD195US setting. Incompatible
selections are cleared when the program changes and rejected on Save.
Selections are staged locally; selecting a field does not write to the appliance. Save sends
the program, modifier, and delay in order because changing the program can
clear the modifier. Setting a delay can arm the appliance immediately. No new
start command or automation is included. Ambiguous combinations of modifier
bits are rejected; unrelated bits are preserved.

Upper-drawer Heavy and Medium, and Sanitize and Extra Dry, were observed in
readback. Medium, Extra Dry and a one-hour delay were written in a controlled
test. The other new settings have not been independently tested on this model.
The user reports both drawers work with these settings. A seven-hour lower
delay was observed counting down in Home Assistant. The user reports SmartHQ
supports up to twelve hours; longer delays have not all been independently
tested by this fork.

The custom integration uses a commit-pinned
[SDK fork](https://github.com/tylermsellers/gehome/tree/dishdrawer-controls)
for typed controls and response-correlated state reads. Cloud state can lag,
and the three writes are not atomic against changes made on the appliance or
in another app. A failed Save may have applied some settings; check the
appliance before retrying. Actual wash start after the observed countdown has
not been verified.

# GE Home Appliances (SmartHQ)

[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]](LICENSE)
[![hacs][hacsbadge]][hacs]

Home Assistant custom integration (`cloud_push`) for GE WiFi-enabled (SmartHQ) appliances, built on `gehomesdk`.

**Forked from Andrew Mark's [repository](https://github.com/ajmarks/ha_components).**

> **Official GE Integration Note:** GE has started building an official SmartHQ integration at [geappliances/geappliances-smarthq-integration](https://github.com/geappliances/geappliances-smarthq-integration) using the newer Digital Twin API. You may want to evaluate it if it meets your needs.

## Supported Appliances

* **Kitchen:** Oven, Cooktop (Standard, Gas, Electric), Range Hood, Microwave, Advantium, Toaster Oven
* **Refrigeration:** Fridge, Beverage Center
* **Dishwashing:** Dishwasher, Dual Dishwasher (F&P)
* **Beverage & Ice:** Café Coffee Maker, Espresso Maker, Opal Ice Maker, Under-Counter Ice Maker
* **Laundry:** Washer, Dryer, Combination Washer/Dryer
* **Water:** Whole Home Water Filter, Whole Home Water Softener, Whole Home Water Heater
* **Climate / HVAC:** A/C (Window, Split, Portable, Built-In), Dehumidifier

See [Supported Devices & Functions](docs/supported_devices.md) for the full per-appliance breakdown and cross-appliance resource sensors.

## Documentation

* [Supported Devices & Functions](docs/supported_devices.md)
* [Configuration, Options & Removal](docs/configuration.md)
* [Actions (Services) & Examples](docs/actions_and_examples.md)
* [Data Updates, Limitations & Troubleshooting](docs/troubleshooting.md)

## Installation

### Marketplace or HACS

This experimental repository is `https://github.com/tylermsellers/Fisher-Paykel-GE-Home`.
Its integration domain is `ge_home`, the same as upstream. Do not install it
alongside an existing source: Marketplace prevents two repositories from
owning the same domain, and a safe migration has not yet been established.

### Manual

1. Open your Home Assistant configuration directory (where `configuration.yaml` lives) and create `custom_components/ge_home` if it does not exist.
2. Copy all files from `custom_components/ge_home/` in this repository into that folder.
3. Restart Home Assistant.

## Quick Setup

1. Ensure your appliance is registered in [SmartHQ](https://www.geappliances.com/connect) and you have accepted the Terms of Use at [accounts.brillion.geappliances.com](https://accounts.brillion.geappliances.com).
2. In Home Assistant, go to **Settings → Devices & Services → Add Integration** and select **GE Home (SmartHQ)**.
3. Enter your SmartHQ email, password, and region (`US` or `EU`), and complete MFA verification if prompted.

For post-install options (`device_identifier`, `preferred_oven_mode`), re-authentication, and removal steps, see [Configuration, Options & Removal](docs/configuration.md).

## Range Hood HomeKit Controls

Range hoods expose native `fan` (low, medium, high, and boost preset) and `light` entities when the appliance reports hood fan speed and light level controls. Legacy select entities remain available for compatibility but are disabled by default for new installs.

## Contributing & AI-Assisted Development

Contributions, including those created with AI coding assistants, are welcome, provided they meet the repository's quality and verification standards:

* **Follow project guidelines:** Point your AI tool at [`AGENTS.md`](AGENTS.md) and [`docs/standards/`](docs/standards/) before making changes, and respect the SDK vs. integration boundary (ERDs and hex converters belong in `gehomesdk`, while Home Assistant entities and device quirks belong here).
* **No guessed device behavior:** New entity mappings, model quirks, and service behavior should be backed by real appliance debug logs, SmartHQ definitions, or `gehomesdk` support, not AI assumptions.
* **Human review & verification required:** Contributors are responsible for all submitted code. Before opening a PR, run the full check suite (`unittest`, `ruff`, `pyright`, and `pyrefly`) and verify no credentials or OAuth tokens are included.
* **Disclose in PRs:** Briefly note in your pull request if AI tools were used and whether the changes were tested against a real Home Assistant instance/appliance or offline unit tests only.

## Home Assistant UI Examples

Entities card:

![Entities](https://raw.githubusercontent.com/simbaja/ha_components/master/img/appliance_entities.png)

Fridge controls:

![Fridge controls](https://raw.githubusercontent.com/simbaja/ha_components/master/img/fridge_control.png)

Oven controls:

![Oven controls](https://raw.githubusercontent.com/simbaja/ha_components/master/img/oven_controls.png)

A/C controls:

![A/C controls](https://raw.githubusercontent.com/simbaja/ha_components/master/img/ac_controls.png)

## Change Log

See [CHANGELOG.md](CHANGELOG.md) for release history.

[commits-shield]: https://img.shields.io/github/commit-activity/y/simbaja/ha_gehome.svg?style=for-the-badge
[commits]: https://github.com/simbaja/ha_gehome/commits/master
[hacs]: https://github.com/custom-components/hacs
[hacsbadge]: https://img.shields.io/badge/HACS-Custom-orange.svg?style=for-the-badge
[license-shield]: https://img.shields.io/github/license/simbaja/ha_gehome.svg?style=for-the-badge
[releases-shield]: https://img.shields.io/github/release/simbaja/ha_gehome.svg?style=for-the-badge
[releases]: https://github.com/simbaja/ha_gehome/releases
