<p align="center">
  <img src="assets/spoolio-banner.png" alt="Spoolio" width="600">
</p>

<p align="center">
  <a href="https://cloud.orcaslicer.com/p/361caf943845"><img alt="OrcaCloud Subscribers" src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fapi.orcaslicer.com%2Fapi%2Fv1%2Fplugins%2Fshare%2F361caf943845&query=%24.subscriber_count&label=OrcaCloud%20Subscribers&style=flat-square&color=7E86F0&cacheSeconds=3600"></a>
  <a href="https://cloud.orcaslicer.com/p/361caf943845"><img alt="OrcaCloud Likes" src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fapi.orcaslicer.com%2Fapi%2Fv1%2Fplugins%2Fshare%2F361caf943845&query=%24.like_count&label=Likes&style=flat-square&color=7E86F0&cacheSeconds=3600"></a>
  <a href="https://cloud.orcaslicer.com/p/361caf943845"><img alt="Release" src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fapi.orcaslicer.com%2Fapi%2Fv1%2Fplugins%2Fshare%2F361caf943845&query=%24.version&label=Release&prefix=v&style=flat-square&color=7E86F0&cacheSeconds=3600"></a>
  <a href="LICENSE"><img alt="Licence: PolyForm Shield 1.0.0" src="https://img.shields.io/badge/Licence-PolyForm%20Shield%201.0.0-7E86F0?style=flat-square"></a>
  <img alt="OrcaSlicer 2.5+" src="https://img.shields.io/badge/OrcaSlicer-2.5%2B-5A61C9?style=flat-square">
  <img alt="Python, single file" src="https://img.shields.io/badge/Python-single%20file-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="No extra packages" src="https://img.shields.io/badge/Dependencies-none-2E9E6A?style=flat-square">
</p>

# Spoolio for OrcaSlicer

Spoolio is a Bambu Lab inspired filament management plugin for OrcaSlicer. It reads your spools from your self-hosted [Spoolman](https://github.com/Donkie/Spoolman) server or your Bambu Cloud account, shows what is loaded on each of your printers, follows your prints live and books the filament they used back to Spoolman. It works with Bambu Lab, Klipper (Moonraker), PrusaLink, OctoPrint, Creality K1/K2 and Flashforge printers.

## Key Features
- **Spool cards:** Showing colour (including multi-colour spools), vendor, remaining weight, a progress bar in the spool's own colour and material / colour hex and diameter details, in one or two columns.
- **Two sources:** Your self-hosted Spoolman server, or your Bambu Cloud account.
- **Add and edit spools:** Add a spool or edit one without having to leave OrcaSlicer.  Live Link also offers to add spools that do not exist in your library yet.
- **RFID:** Reads from the spool's `tag` extra field when present, or Spoolman's own `tag` field (requires Spoolman v0.27.0 or newer).
- **Printer tab:** A card per printer showing what is loaded in each AMS, external spool, toolhead or MMU gate. Build your printers by hand and assign your spools to the slots, or link them for live data, with either spool source.
- **Live Link:** Connect directly to your printers on your local network. Bambu Lab printers in LAN mode, Klipper (Moonraker, with Happy Hare gates read from the printer), PrusaLink, OctoPrint, and Creality K1/K2 and Flashforge printers on stock firmware.
- **Print Progress:** Every linked printer's job, percentage, layer, time left and finish time in one panel, plus the slot or toolhead feeding the print.
- **Filament usage booking:** With Spoolman, after a print finishes Spoolio books the grams each spool used. Ask first, book automatically or don't track, and undo a booking if you got it wrong.
- **Slice Sync:** After each slice, Spoolio checks you have enough filament loaded, and fills in the spool on each toolhead of your Klipper, PrusaLink and OctoPrint printers from the sliced filaments.
- **Statistics:** Filament used, prints booked and what it cost as well as waste from supports and purge, weekly use by colour, materials, your most used spools and those running low and your full print history.
- **OrcaSlicer presets:** Turns your Spoolman spools into OrcaSlicer filament presets. Changes you make to them in OrcaSlicer, from flow ratio to fan speeds, can be saved back to Spoolman, per printer, nozzle size and nozzle type.
- **Status card and drying:** Rest the pointer on a spool to see its usage trend, recent prints and when it's next due for drying.

## Other Features
- **Filter, sort and group:** By material, manufacturer or location.
- **Low-stock warning:** Spools under your low-stock threshold have their remaining weight colour graded as they get closer to empty.
- **Reorder button:** Switch on the cart icon in `Settings` and low-stock spools get a button that opens a web search for the spool's manufacturer and lot number in Spoolman (or the filament name if there's no lot number).
- **Set up your way:** Every setting on the Settings page has a live preview beside it. How cards look, weight as grams, percentage or both, thresholds, print progress, stats currency and more.
- **Customise** the look and feel of your workflow with your own themes, share them across platforms and with other users or use Orca's inbuilt theming.  The choice is yours.
- **Languages:** English, German, Spanish and French, under ***Appearance***.
- Built for **Windows, macOS and Linux** (x86_64 and arm64).

## Images

<p align="center">
  <img src="assets/orca-cloud/spoolio-hero.png" alt="Spoolio" width="800">
</p>
<p align="center">
  <img src="assets/orca-cloud/spoolio-store-image-spool-list.png" alt="Spoolio spool list" width="800">
</p>
<p align="center">
  <img src="assets/orca-cloud/spoolio-store-image-printer.png" alt="Spoolio print progress" width="800">
</p>
<p align="center">
  <img src="assets/orca-cloud/spoolio-store-image-supported-printers.png" alt="Spoolio supported printers" width="800">
</p>
<p align="center">
  <img src="assets/orca-cloud/spoolio-store-image-stats.png" alt="Spoolio statistics" width="800">
</p>
<p align="center">
  <img src="assets/orca-cloud/spoolio-store-image-settings.png" alt="Spoolio settings" width="800">
</p>

## Requirements

- A current OrcaSlicer 2.5.0+ build.
- A self-hosted Spoolman server (v0.27.0 or newer required to show RFID tags), or a Bambu Cloud account.
- For Live Link: a printer on the same network as your computer. Bambu Lab printers need LAN mode on. Klipper, PrusaLink and OctoPrint support hasn't been tested on real hardware yet.

## Install

**From Orca Cloud:** subscribe to Spoolio in the Plugin Hub, then in
OrcaSlicer open ***File > Plugins***, click ***Refresh*** and tick ***Activate***.

**Manually:** download `spoolio-<version>-py3-none-any.whl` from the [latest release](../../releases/latest). The same file works on Windows, macOS and Linux. In OrcaSlicer open ***File > Plugins***, click the arrow next to ***Browse plugins***, choose ***Install local plugin*** and pick the file.

Or place it yourself in its own folder called `spoolio` inside OrcaSlicer's plugin directory (one Spoolio file per folder):

| OS | Plugin directory |
|---|---|
| Windows | `%APPDATA%\OrcaSlicer\orca_plugins\` |
| macOS | `~/Library/Application Support/OrcaSlicer/orca_plugins/` |
| Linux | `~/.config/OrcaSlicer/orca_plugins/` |

Restart OrcaSlicer, then tick ***Activate*** for Spoolio. A **Spoolio** tab appears in the top bar.

**Updating from 0.18.0 or earlier:** if you installed a `.py` file by hand, remove it once the wheel is installed. If you use Advanced Tuning, read [Moving from Advanced Tuning](#moving-from-advanced-tuning) before you confirm the ***Move Values*** popup.

## Set Up

The Spoolio tab opens on its Settings page on first run. Enter your Spoolman server address (for example `http://raspberrypi.local:7912`), click ***Test***, once the connection is confirmed then ***Save & Close***, which takes you back to your spool list. Reopen the page any time with the ***Settings*** tab.

Prefer Bambu Cloud? Choose ***Bambu Cloud*** under ***Choose Your Source***, enter your Bambu email and password, pick Global or China, and enter the verification code if Bambu asks for one. Spoolio never stores your password, only the sign-in token Bambu returns, and ***Sign Out*** removes it.

OrcaSlicer asks before a plugin does anything sensitive. Expect a prompt the first time the plugin connects to Spoolman or Bambu Cloud, and another the first time you click a reorder cart to open your browser.

> [!NOTE]
> ### Printer Tab
> The **Printer** tab sits beside **Spools** and shows a card for each of your printers. Click ***+ Add Printer***, then add an AMS, or an external spool (or toolheads and an MMU for Klipper, PrusaLink and OctoPrint printers) to match your setup, and use ***+ Assign Spool*** to choose which of your spools is in each slot. This is stored in Spoolio only and nothing is changed in Spoolman or Bambu Cloud. With Bambu Cloud, spools your library has linked to a slot also show, but that can lag behind what is physically loaded.
>
> ### Live Link
> To read a printer directly, press ***Live Link*** on its card and pick the ***Printer Type***:
> - **Bambu Lab:** enter its IP address and access code, found in the printer's network settings with LAN mode on. The serial number is read from the printer automatically; you only need to type it if the printer asks for it.
> - **Klipper (Moonraker):** enter the address you open Mainsail or Fluidd with. An API key is only needed if Moonraker asks for one. If you run Happy Hare, the gates and their colours come straight from the printer.
> - **PrusaLink:** enter the printer's address and the username and password from ***Settings > Network > PrusaLink*** on the printer.
> - **OctoPrint:** enter its address and an application key made under ***Settings > Application Keys***.
> - **Creality Print:** for K1 and K2 printers on stock firmware. Enter the printer's address. If your printer is rooted and runs Moonraker, choose Klipper (Moonraker) instead.
> - **Flashforge:** for printers on stock firmware, such as the Creator 5 Pro. Enter the address, serial number and check code from the network settings on the printer's screen.
>
> Linked printers show **Live via LAN Mode**, **Live via Moonraker**, **Live via PrusaLink**, **Live via OctoPrint**, **Live via Creality Print** or **Live via Flashforge**, and their jobs appear in **Print Progress** at the top of the tab. Spoolio keeps access codes and keys in a private file on your computer and only reads from the printer, except for remapping Happy Hare gates after a slice (see [Slice Sync](#slice-sync)). Removing a printer also removes its Live Link.
>
> ### Filament Usage Booking
> With Spoolman as your source and a Live Link on the printer, Spoolio can book the filament a print used. Under ***When a Print Finishes*** choose ***Ask Me Before Booking***, ***Book Automatically*** or ***Do Not Track***.
> - **Bambu Lab:** when a print starts, Spoolio downloads the job's `.3mf` from the printer and uses the grams it lists for each slot, falling back to your sliced G-code if it can't. Each slot's spool is matched to your Spoolman spools by RFID: the `tag` extra field on the spool (or the long serial Bambu uses for RFID detection). A spool without a tag is booked too if you assign it to its AMS slot on the Printer tab.
> - **Klipper, PrusaLink and OctoPrint:** the grams come from the print file, booked to the spool you assigned to each toolhead or gate. You're always asked before these are booked.
> - **Creality and Flashforge:** assign a spool to each slot or toolhead by hand. Creality uses the file weight the printer gives, or your last slice if it gives none. Flashforge printers don't report grams, so they always come from your last slice.
>
> Your last five prints sit under **Recent Bookings**, where you can change the spool or grams before booking. Once booked, ***Undo*** adds the weight back to each spool in Spoolman. Slots whose spool can't be identified, cancelled prints (estimated from the progress) and prints that finished while Spoolio wasn't connected always need booking by hand, and nothing is booked twice. Bambu Cloud has no booking, as there is no way to write to its filament library.
>
> ### Adding and Editing Spools
> When Spoolman is selected as your source, a pencil icon next to the spools name enables you to edit the preset, or you can add a new one with the `+ Add Spool`. The card walks you through the initial setup. The **OrcaSlicer Settings** step holds the calibrated values and other settings for that filament's presets (see [OrcaSlicer Settings](#orcaslicer-settings)).
>
> To track drying, set ***Dry Every (Days)*** on the Filament step and ***Last Dried*** on the Storage step. Both are saved in Spoolman as extra fields.
>
> Bambu users who have Live Link enabled, Spoolio will detect a new RFID spool that isn't in your library and offer to create one for you. Most of the details should be identified from the RFID chip already.
>
> ### OrcaSlicer Presets
> Under ***Configure OrcaSlicer Presets*** in Settings, switch on ***Add Spoolman Spools as OrcaSlicer Filament Presets*** and tick the printers from your Printer tab to make presets for. Spoolio matches each one to its OrcaSlicer printer, so you choose the printer and the presets work with any of its nozzles. Nozzle sizes that need different values get a preset each, with the size in its name, such as `(0.4 nozzle)`.
> - Make **one preset per filament** or **one per spool**. Presets are named after your printer e.g. `PLA Matte - Black @ Bambu H2C`, and only show when that printer is selected.
> - A spool loaded in a printer, on the Printer tab or picked up by Live Link from its RFID tag, only gets that printer's preset. Spools on the shelf get one for every ticked printer. ***Use With*** in Edit Spool or Add Spool lets you choose yourself.
> - Under **Values From Spoolman**, choose which of colour, nozzle and bed temperatures, density and diameter, and cost come from Spoolman. Anything else comes from the printer's own preset for that material, or one you choose per material under **Base Presets**.
> - Tick ***Match Spoolman Extra Fields*** to also use any extra field you made in Spoolman whose key is an OrcaSlicer filament setting, such as `fan_max_speed`.
> - Presets stay in sync with Spoolman and are removed when you archive or use up a spool. They're kept on your computer and can be uploaded to OrcaCloud for backup.
>
> ### OrcaSlicer Settings
> Switch on ***Save OrcaSlicer Settings*** under ***Configure OrcaSlicer Presets*** to keep any filament setting in Spoolman, including flow ratio, pressure advance, max volumetric speed and retraction. There are two ways to set them:
> - **In OrcaSlicer:** change a Spoolio preset and slice. Spoolio asks which changes to save, and whether each one is for this printer and nozzle size, this printer or all printers. You can also have changes saved automatically.
> - **In Spoolio:** open ***Edit Spool > OrcaSlicer Settings***. **Calibrated Values** has a grid by nozzle size and nozzle type for flow ratio, pressure advance, max volumetric speed and retraction. ***Load From OrcaSlicer*** fills it in from the preset you have selected. **Other Settings** has a searchable list of the other filament settings, so you don't need to know their exact names.
>
> With one preset per spool, ***This Spool Only*** saves values that override the filament's for just that spool. A Bambu printer that has calibrated pressure advance (K) for an RFID spool in its AMS is offered as that printer's value with ***Update Spoolman***.
>
> **Which value wins.** When two places give the same setting, Spoolio uses the first one in this list:
> 1. Saved OrcaSlicer Settings
> 2. Matching Spoolman extra fields, if ticked
> 3. Spoolman's own fields (colour, temperatures, density and cost)
> 4. The base preset
>
> **Where they're stored.** Everything is kept as JSON in one Spoolman extra field called `orca_settings`, on the filament, or on the spool for ***This Spool Only***. ***Review Settings*** lists what is stored. Each block is named after what it applies to:
> ```json
> {
>   "*": {
>     "fan_max_speed": "100",
>     "filament_max_volumetric_speed": "15"
>   },
>   "0.2mm": {
>     "filament_max_volumetric_speed": "2"
>   },
>   "My Printer 0.4mm": {
>     "enable_pressure_advance": "1",
>     "pressure_advance": "0.04"
>   }
> }
> ```
> `"*"` is for all printers. A block can also name a printer, a nozzle size, a nozzle type such as `"High Flow"`, or a combination in that order. The most specific block wins: printer and nozzle size first, then nozzle size, then printer, then `"*"`.

> [!WARNING]
> **Editing `orca_settings` by hand in Spoolman.** Use Edit Spool where you can. If you do edit the field, check it with a JSON validator first and put every value in quotes, numbers too (`"15"`, not `15`). Spoolio 0.19.0 can't read invalid JSON and replaces the whole field the next time it saves to that filament or spool. Values without quotes are dropped in the same way.

> [!NOTE]
> ### Moving from Advanced Tuning
> From 0.19.0, Advanced Tuning is part of OrcaSlicer Settings. If you used it before, a ***Move Values*** popup offers to copy your values from the old tuning fields into `orca_settings`.
> - **Before you move:** back up your Spoolman database, or at least copy the contents of any `orca_settings` fields you have edited by hand.
> - **What is copied:** only the values that were ticked under Advanced Tuning before you updated. Settings already in `orca_settings` are kept, as long as the field holds valid JSON. If both have a value for the same setting and the same printer or nozzle, the tuning value is used.
> - **What isn't copied:** values that weren't ticked stay in their old fields only, and Spoolio no longer uses them as tuning values. Add the ones you want under ***Edit Spool > OrcaSlicer Settings > Calibrated Values***.
> - **Delete Old Fields** removes the old fields and their values from every filament and spool, including those that weren't copied. It can't be undone, so check your values first.
> - ***Not Now*** keeps everything as it is. Spoolio goes on reading the old fields, and you can move later with the ***Move Values*** link in Settings.
>
> **Lost settings after moving?** With its default SQLite database, Spoolman makes a backup every night and keeps the last five. Copy its `backups` folder somewhere safe straight away. The old `orca_settings` value can be read from a backup without restoring the whole database. [Issue #27](../../issues/27) shows how.
>
> ### Statistics
> The **Stats** tab is built from the prints Spoolio books, so it starts filling once booking is on. Pick a period to see filament used, prints booked, cost, low stock and wasted filament including that from supports and purge, weekly use split by colour, materials, your most used spools, those running low with a rough time left, and how much went on the model with your most wasteful prints. Calibration prints (flow rate, pressure advance, temperature and retraction towers, input shaping tests and the like) are recognised by their name and shown as their own **Calibration** slice and chip in your print history, so they don't count as waste. Costs come from your spool prices in Spoolman. You can switch the tab off or change the currency symbol under ***Configure Stats*** in Settings. History keeps being recorded while the tab is hidden.

> [!IMPORTANT]
> ### Bambu Cloud Limitations
> - **Unofficial and experimental.** This uses Bambu's unofficial cloud service, which Bambu can change without notice. If it stops working, sign out and back in, if that still fails then please report it.
>     - **Sign-in expires.** Spoolio keeps only the sign-in token, not your password, so when Bambu expires the token you'll be asked to sign in again from Settings.
> - Spoolio can only ***read*** your Bambu filament library but cannot write to it, so nothing you do in Spoolio changes your Bambu spools.
> - Filament usage booking is ***<ins>only</ins>*** available with Spoolman. Spoolio has no way to write used weight back to the Bambu library.
> - There is no live AMS through the cloud. A printer in LAN mode isn't bound to your account, so Bambu Cloud doesn't list it and sends no AMS data. Use ***Live Link*** (works with either source) for live slots, or assign spools by hand.
> - The spools your library has linked to a slot are a representative view only and can differ from what is physically loaded.
> - The Printer tab setup is local. Printers, slots and assignments you set up are stored in Spoolio on your computer, not in your Bambu account.
>
> ### Live Link and Booking Limitations
> - Live Link needs the printer on the same network as your computer, and only connects while the Printer tab is open or usage booking is on.
> - Klipper, PrusaLink and OctoPrint printers are checked every 3 seconds while printing and every 15 seconds when idle, so a new print can take a few seconds to appear.
> - If Moonraker is linked to Spoolman, or an OctoPrint Spoolman plugin is installed, the printer may already book its own usage. Spoolio warns you, so check Spoolman before booking those prints.
> - PrusaLink printers with more than one toolhead don't report which one is printing, so no toolhead is highlighted.
> - Undo sets the spool's used weight in Spoolman back by the booked amount. If you changed that spool's weight in Spoolman since, check it after undoing.

> [!TIP]
> ### Slice Sync
> After each slice, Spoolio compares the filament the plate needs with what is left on your spools. You get a short-lived notification when there is enough, and one that stays until you dismiss it when there may not be enough filament loaded.
>
> To use it, switch on ***Spoolio Slice Sync*** in your process settings, under ***Others > Slicing Pipeline Plugin***. If you used it before 0.10.0, when it was called Spoolio Filament Check, you may need to switch it on again. The results also appear in a **This Plate** panel on the Printer tab, where **Re-check** runs it again with fresh data and **Dismiss** hides it until the next slice. You can hide the notifications and the panel, or change the safety margin (10% by default), on the Settings page.
>
> - Each filament the plate uses is matched to spools in Spoolman by vendor, material and colour. Slots that hold the same filament are treated as one supply, because the AMS moves on to the next spool of the same filament when one runs out: their use is added together and compared with the spools' combined weight. Spare spools that aren't loaded never count towards it.
> - If a matching spool is too low to cover the print on the plate, and you have another spool available to the one that is loaded, you get a warning to make sure the right spool is loaded. Archive finished spools in Spoolman so they aren't counted.
> - If no spool matches, or Spoolman can't be reached, you get a short note and nothing else.
> - Slicer figures are estimates and real use can differ a little, so the safety margin gives you headroom.
> - Multi-colour spools are matched on their main colour only.
>
> **Toolheads from your slice.** When you slice for a linked Klipper, PrusaLink or OctoPrint printer, Slice Sync also matches each sliced filament to your spools and fills in its toolheads (or MMU gates). One match is set straight away, several ask you to pick. With more than one of these printers linked, the Printer tab asks which OrcaSlicer printer belongs to which, and you can turn it off per printer under Live Link. Bambu printers are left alone, as they report their own.
>
> **Happy Hare.** Spoolio finds the gate holding each sliced filament and remaps the tools to match (`MMU_TTG_MAP`). It leaves the map alone while the printer is busy, and tells you which tools to set yourself if more than one gate matches. ***Stop Remapping From Slices*** turns it off.

## Also by me: Purgatory

<a href="https://github.com/danm1989/purgatory-orcaslicer"><img alt="Purgatory on GitHub" src="https://img.shields.io/badge/check%20out-Purgatory%20for%20OrcaSlicer-7E86F0?style=for-the-badge&logo=github"></a>

[**Purgatory**](https://github.com/danm1989/purgatory-orcaslicer) is my other OrcaSlicer plugin. It shows where your purge goes on multi-colour prints, helps you find the lowest flush each colour swap really needs, and tracks the time, filament and money you could save.

## Feedback

Encounter a problem or have an idea? Please
[report a bug](../../issues/new?template=bug_report.yml) or
[request a new feature](../../issues/new?template=feature_request.yml).

## Acknowledgements

- [**Spoolman**](https://github.com/Donkie/Spoolman) by Donkie and contributors.
- [**OrcaSlicer**](https://github.com/OrcaSlicer/OrcaSlicer) by SoftFever and
  contributors.
- The **Bambu Handy** app, whose spool cards inspired the design.

This is an independent project and is not affiliated with or endorsed by Spoolman, OrcaSlicer, Bambu Lab, Prusa Research, Klipper, OctoPrint, Creality or Flashforge.

## License

From 0.10.0, Spoolio is licensed under the [PolyForm Shield License 1.0.0](LICENSE). You can use, change and share it, just not to build a competing product. Versions 0.9.6 and earlier remain under the GNU General Public License v3.0. Contributions need the agreement in [CONTRIBUTING.md](CONTRIBUTING.md).
