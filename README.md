[![SWUbanner](https://raw.githubusercontent.com/vshymanskyy/StandWithUkraine/main/banner-direct-single.svg)](https://stand-with-ukraine.pp.ua/)

# Sabiana BLE for Home Assistant

A Home Assistant custom integration that controls Sabiana fancoils with a CB-Touch control panel over Bluetooth LE. It talks to the unit directly, the same way the Sabiana BLE phone app does. No cloud and no Wi-Fi module are needed.

> This is an unofficial project. It is not made, approved or supported by Sabiana. See [Trademarks and brand images](#trademarks-and-brand-images).

## Supported devices

- Tested: Sabiana Carisma Whisper CFF-ECM with the CB-Touch panel (model code 5020, "Whisper CFF-ECM Touch"; main firmware 0.51, BLE firmware 1.08).
- Home Assistant discovers every unit that advertises the Bluetooth name `SVEV`, `SVET`, `SVBT` or `SVBA`. These are the names the Sabiana BLE app looks for. Units other than the tested one may need changes: for example, RVU units use a different settings command.

## What you get per unit

- **Climate:** off, cool, heat and fan only (heat-cool only if the unit reports auto mode); setpoint per mode in 0.5 °C steps, within the range the unit reports; fan auto or levels 1–10 in 0.5 steps; room temperature. Attributes: night mode, timer, alarms, the unit's clock.
- **Switches:** night mode; weekly timer (switches the program stored in the unit on and off).
- **Sensors:** room temperature; thermostat demand; alarm (a problem sensor, with the list of active alarms).

## Requirements

- Home Assistant 2026.11 or later to install from the Marketplace. The integration was tested on 2026.12.
- A Bluetooth adapter or proxy within range of the units that can **make connections**. The integration opens a GATT connection for each read and command.
  - An ESPHome Bluetooth proxy with `bluetooth_proxy: active: true` works.
  - A Bluetooth adapter on the Home Assistant host also works, if it is close enough.

## Installation

### From the Marketplace

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=bytestorm&repository=sabiana_ble&category=integration)

1. Click the button above. It opens this repository in the Marketplace of your Home Assistant (**Settings → Marketplace**). Until the integration is in the Marketplace catalog, the Marketplace offers to add it as a custom repository first.
2. Download the integration.
3. Restart Home Assistant.

### By hand

1. Download the [latest release](https://github.com/bytestorm/sabiana_ble/releases/latest).
2. Copy its `custom_components/sabiana_ble/` folder to `/config/custom_components/sabiana_ble/` in Home Assistant.
3. Restart Home Assistant.

## Setup

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=sabiana_ble)

1. Go to **Settings → Devices & services**. Each unit shows up under **Discovered** as "Sabiana BLE". You can also add the integration with the button above and pick a unit from the list.
2. Give the unit a name.
3. Get the unit key, in one of two ways:
   - **Pairing:** put the unit in pairing mode with the buttons on its panel (the same steps that the Sabiana BLE app asks for), then press **Submit** within the pairing time. The integration asks the unit for its key.
   - **Known key:** if you already have the 10-byte key of the unit, enter it as 20 hex digits. Then no pairing mode is needed.
4. The integration reads the status once to check the key, then adds the device.

## How it works

- Every 15 s the integration connects, asks for the status, reads it, and disconnects at once.
- A command uses one connection: it sends the full settings, reads the status, and disconnects. Home Assistant shows the state the unit reports, about 2 s after the command.
- If the unit does not report the command yet, Home Assistant shows the commanded values for up to 45 s.
- Each command also sets the unit's clock, which the weekly timer uses.

## Known limits

- A unit takes only one Bluetooth connection at a time. While the Sabiana BLE app on a phone is connected to a unit, Home Assistant cannot reach it, and the unit's entities are unavailable until the app lets go.
- Each read or command connects anew, so it takes about 1–2 s.
- The weekly timer programs can only be switched on and off, not edited.
- Only the tested model has been tried. Other models may report fields differently.

## Disclaimer

This software is provided "as is", without warranty of any kind. It is not guaranteed to work with your units, or to work at all. You use it at your own risk. The developer is not responsible for any damage, loss or other problem that comes from using it, including damage to your units, your heating or cooling system, or your property. See sections 7 and 8 of the Apache License 2.0 in `LICENSE`.

## Trademarks and brand images

- Sabiana, the Sabiana logo, Carisma, Whisper and CB-Touch are trademarks or registered trademarks of their owner, Sabiana SpA. This project uses these names only to say which devices it works with.
- This project is not affiliated with, endorsed by, sponsored by or supported by Sabiana. Do not contact Sabiana about problems with it.
- The icon in `custom_components/sabiana_ble/brand/` shows the Sabiana logo. It is rendered from the logo file in the Sabiana BLE Android app. The logo and its rights belong to Sabiana SpA. It is here only so that Home Assistant can show which brand the integration is for, as Home Assistant does for other brands. This project claims no rights in it.

## License

Apache License 2.0, see `LICENSE`. The license does not cover the Sabiana names and logo (see above).
