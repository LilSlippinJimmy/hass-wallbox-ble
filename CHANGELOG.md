# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.5.2]
### Fixed
- The Plugged In binary sensor now treats queued/connected states as connected:
  Queued by Power Boost (10), Discharging (11), connected MID states (12/13),
  and Queued by Eco-Smart (18). Previously a car waiting for Eco-Smart solar
  energy could incorrectly appear unplugged.

## [0.5.1]
### Fixed
- BAPI responses corrupted by duplicated/overlapping BLE notification chunks
  can now be recovered when they contain a complete embedded response. This
  avoids reconnect loops when a short response such as the serial-number read
  is reassembled with duplicated fragments after a restart.

## [0.5.0]
### Added
- Power Boost / Eco-Smart power-meter support through the charger's Bluetooth
  `r_dca` readout. Adds signed net grid power, positive-only import/export
  power, cumulative import/export energy suitable for the Home Assistant
  Energy dashboard, a meter lifetime-energy diagnostic, and disabled-by-default
  per-phase power/current/voltage diagnostics.
- Grid import/export energy is integrated locally from signed net power and
  persisted across restarts. Measurement gaps are not back-filled, avoiding
  large invented corrections after Bluetooth or Home Assistant outages.

## [0.4.5]
### Fixed
- Entities no longer flap to unavailable (and back) during brief Bluetooth
  reconnects, which was creating duplicate history entries for every entity
  at once — even static ones like OCPP Status — and could fire spurious
  state-change automations. The coordinator now keeps serving the last-known
  data for up to ~2 minutes of continuously failed polls before marking
  entities unavailable; a genuine sustained outage still shows unavailable.

## [0.3.0]
### Fixed
- **BLE link stability (major).** The integration no longer force-pairs the
  charger on every connect cycle, which was the root cause of
  `Insufficient authorization (8)` pairing failures and a constant
  disconnect/reconnect storm. The connect lifecycle now mirrors the official
  Wallbox app: it skips bonding when the device is already bonded and triggers
  encryption on demand by reading the protected "mode" characteristic, only
  falling back to a single bond when the device is genuinely not bonded.
- **Schedule edits no longer break the integration.** Setting a schedule slot's
  start time and then immediately its stop time previously raced on the BLE
  link and could push the Time entity to `unavailable` with the stop time lost.
  The two edits are now coalesced into a single atomic schedule write.
- The per-operation BLE timeout was relaxed (3s to 8s) and now retries once
  before treating the link as dead, so a single slow reply no longer forces a
  full reconnect.

### Added
- `set_schedule_full` service to set a slot's start, stop and days (and optional
  max current) atomically in one call.

### Changed
- User-initiated schedule writes now wait briefly for the BLE link to be ready
  and retry once, deferring quietly instead of erroring when the link is
  momentarily reconnecting.

## [0.2.9]
### Changed
- The "Plugged In" binary sensor now works on OCPP-controlled chargers too. It
  derives plug state from the charger's realtime status (`r_sta.charger_status`),
  which distinguishes a connected car (e.g. status 19, waiting-to-unlock) from
  an idle locked charger — a distinction the basic status (`r_dat.st`) can't make
  while the charger is OCPP-locked. The previous OCPP suppression is removed.

## [0.2.8]
### Added
- The **Plugged In** binary sensor is back for non-OCPP-controlled chargers,
  derived from the charger status code (connected when charging, waiting for
  car, waiting for schedule, paused, schedule-ended, or waiting for current —
  `r_dat.st` in states 1/2/3/4/5/8). On OCPP-controlled chargers (e.g. Octopus
  Intelligent) plug state cannot be deduced over BLE — the charger sits
  permanently Locked and the fine-grained realtime status (`r_sta`) is not
  answered — so the sensor is not created (reported unavailable) there.

## [0.2.7]
### Fixed
- Status and other BLE entities no longer freeze on stale values when a
  secondary read times out on a marginal Bluetooth link. The poll now treats
  the core status read (`r_dat`) as the only essential read and makes the
  remaining reads best-effort, preserving the previous value on failure.
### Removed
- The "Plugged In" binary sensor. Over BLE the charger's coarse status
  (`r_dat`) cannot distinguish a connected car while the charger is
  OCPP-locked, so the sensor was unreliable on OCPP-controlled chargers
  (e.g. Octopus). Fine-grained plug state requires the realtime-status
  (`r_sta`) command, which such chargers do not answer reliably over BLE.

## [0.2.6]

### Changed
- Per-day schedule switches are now named `Schedule N — 1 Monday` … `7 Sunday`
  so Home Assistant's name-sorted entity list shows them in weekday order
  instead of alphabetically (Friday, Monday, Saturday, …). Entity IDs are
  unchanged.

## [0.2.5]

### Added
- **Per-day schedule switches** — one switch per day (Monday–Sunday) for each
  of the four slots, so you can pick any combination of days. Grouped under the
  device's Configuration section. A schedule must keep at least one day
  selected (turning off the last day is refused, matching the Wallbox app).

### Changed
- `wallbox_ble.set_schedule`: `days` is now **required** (no "all" default) and
  accepts a day-name list (`[mon, wed, fri]`), a keyword (`all`/`weekdays`/
  `weekends`), a comma string, or a bitmask integer. Zero days is rejected.
- Setting a schedule **start** time on an empty slot now defaults the **stop**
  to start + 1 minute (and setting stop defaults start to stop − 1 minute),
  instead of a fixed 23:41. A new slot still defaults to all days (refine with
  the per-day switches).

### Removed
- The single-select "Schedule Days" entity from 0.2.4, replaced by the per-day
  switches above.

## [0.2.3]

### Added
- **OCPP Status** sensor — live OCPP backend connection state (Connected, Not
  activated, Connection error, Connection rejected, …) from `r_dat.ocpp` /
  `r_sta.ocpp_status`. Complements the static **OCPP Enabled** binary sensor.

### Docs
- README: guidance to remove the charger from your phone's Bluetooth list so
  the Wallbox app falls back to cloud and stops contending for the single BLE
  link.

## [0.2.2]

### Fixed
- Removed the `categories` manifest key: it is only valid for core integrations
  and was failing hassfest validation on this custom integration.
- Removed the unused `render_readme` key from `hacs.json`.

## [0.2.1]

### Added
- In-repo brand assets (`custom_components/wallbox_ble/brand/`) so the HACS
  brands validation passes.
- (Reverted in 0.2.2) Manifest `categories` key.

## [0.2.0]

### Added
- Live **session** sensors: energy, power, duration, grid energy, green energy.
- **Last session energy** sensor.
- **Lock Status** sensor (read-only).
- **Plugged In** and **OCPP Enabled** binary sensors.
- **Max Charging Current** number entity (write via `w_mxI`, read back).
- **Reboot** button (`rebot`).
- **LED halo standby** controls: **Halo Standby Light** switch and **Halo
  Brightness** number (`g_halocfg`/`s_halocfg`, read-modify-write).
- **Timezone** diagnostic sensor (`g_tzn`).
- **Battery** sensor — vehicle state-of-charge (%) from `r_lse.soc`, shown only
  when the EV reports SoC to the charger.
- Diagnostic sensors: **Firmware Build**, **WLAN MAC**, **Serial Number**
  (read once at startup). Firmware Build is the internal build number reported
  over BLE (e.g. 181); the dotted app version (e.g. 6.7.43) is cloud-only.
- OCPP awareness: documented which controls the OCPP backend owns; charging and
  lock are kept read-only under OCPP.

### Changed
- **BREAKING:** the **Charging** control is now a read-only `binary_sensor`
  instead of a `switch`. Under OCPP you cannot reliably force a charge locally,
  so it only reflects state. Remove any automations that called
  `switch.turn_on/off` on the old charging switch.
- Static info (firmware, MAC, OCPP flag, serial) is read once at startup rather
  than every poll, to keep the BLE link light.

## [0.1.0] - Initial public release

### Added
- Local BLE control of Wallbox Pulsar / Pulsar Plus chargers (no cloud).
- Bluetooth auto-discovery and manual device add, with optional BLE PIN.
- Persistent background connection with event-driven drop detection and
  exponential back-off reconnect.
- Sensors: status, charge power, charging current, max available current,
  schedule count, and per-slot schedule details.
- Charging start/stop switch.
- Editable per-slot schedule start/stop time entities.
- Schedule delete via per-slot buttons and the `wallbox_ble.delete_schedule`
  service (emulated by rewrite-and-compact on firmware with no native delete).
- `wallbox_ble.set_schedule` and `wallbox_ble.probe` services.
- Configurable BLE poll interval via the options flow.
