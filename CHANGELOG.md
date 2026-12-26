## v1.14.0 - 2026-12-26

Settings, entity names, errors and docs are in English; data from Bakaláři stays as the school wrote it. Existing entity ids don't change. Absence commands also take today, tomorrow and yesterday. See PRs #7 and #8.

## v1.9.0 - 2026-12-03

### What's New

### ✨ New Features

- Homework as a to-do list `todo.Úkoly - <child>` for each child. The standard `todo-list` card is enough; a custom card is not required, though one will be added for convenience.
- Each item has the format `<subject>: <assignment>`, a due date, and the teacher and note in the description. Checking an item marks the homework as done in Bakaláři, and unchecking marks it as not done; the text and due date cannot be changed. (#124, fixes #107) @sairon
- `Úkoly - <child>` sensor. The state is the number of homework items to do according to the Bakaláři server, and the `homeworks` attribute contains the full list (assignment, due dates, subject, teacher, attachments, `finished`, `done`, `closed`, `is_new` flags). Note: the sensor state may be lower than the number of unchecked items in the list, as the server does not count homework that the teacher has already marked as done. (#124) @sairon
- **Configure → Homework settings → Days back** setting (0 to 365, default 7) controls how old homework items are fetched. `bakalari_new_homework` event for newly assigned homework (the first fetch after HA startup does not fire the event), `bakalari.refresh_homeworks` service, and optional `scan_interval_homeworks` interval (default 1 hour). (#124) @sairon

### 🐛 Bug Fixes

- Since version 1.7.0, the integration setup dialog either got stuck on "Loading school list" or closed immediately with "Settings saved", making it impossible to add a child. Loading the school list now runs in its own step; when loaded from cache, no spinner is shown and the menu opens directly. (#126) @schizza
- The integration can only be added once. All children and schools belong in a single entry; a second entry broke `bakalari.*` services. Users with multiple existing entries will see a notice in **Settings → Repairs** with instructions on how to merge them. Services also look up the entry when called, so removing an entry no longer causes failures until restart. (#125) @schizza

### 🧹 Refactoring / Maintenance

- `async-bakalari-api` 0.12.0 library with the new `Homeworks` module. (#124) @sairon
- The settings menu is now named "Bakaláři integration settings" instead of "Manage children", as it now also includes homework settings. (#124) @sairon

### ⚠️ After Updating

Home Assistant will automatically install library 0.12.0 on the first startup after updating. If the integration fails to load and the log shows `cannot import name 'Homeworks' from 'async_bakalari_api'`, restart Home Assistant once more. In Docker, you can alternatively run `pip install async-bakalari-api==0.12.0` inside the container and restart. This error appeared once during local testing on a development version of HA.


---

### 📦 Technical

- Integration version: `v1.9.0`
- Minimum Home Assistant version: `2026.2.3+`
- Library: `async-bakalari-api==0.12.0`
- Previous tag: `v1.8.0`
- Contributors: @sairon, @schizza

## v1.8.0 - 2026-12-01

### What's New

### ✨ New Features

- New `Absence - <child>` sensor. The state is the overall percentage of missed lessons for the school year, calculated from the per-subject breakdown (sum of missed / sum of taught lessons). Attributes contain lesson counts: excused (`excused`), unexcused (`unexcused`), unsolved (`unsolved`), late arrivals (`late`), early departures (`soon`), school events (`school`), and distance learning (`distance_teaching`), as well as the per-subject breakdown (`per_subject`), days with absence (`per_day`), and the school threshold (`percentage_threshold`, `over_threshold`) so exceeding it can be highlighted in a card. If the school does not provide the per-subject breakdown (`ShowAbsencePercentage` permission), the state is `unknown` while the lesson counts remain in attributes. (#121, fixes #110) @schizza
- `bakalari_new_absence` event fires for each day where absence was added or changed, with previous counts in `previous`. The first fetch after HA startup only populates the cache; history is not reported as new. An automation example for notifications is in the README. (#121) @schizza
- `bakalari.refresh_absence` service, `bakalari/get_absence` WebSocket, and optional `scan_interval_absence` interval (default 1 hour). On server outage, the last good snapshot is kept and the sensor does not drop to `unknown`. (#121) @schizza

### 🧹 Refactoring / Maintenance

- `async-bakalari-api` 0.11.0 library with the new `Absence` module for the `absence/student` endpoint. (#121) @schizza
- `services.yaml` describes all integration services, so `mark_message_as_seen`, `refresh_messages`, `refresh_timetable`, and `sign_all_marks` now also appear in Developer Tools. (#121) @schizza

### ℹ️ Note

The API documentation does not describe the meaning of individual absence counters. The mapping is based on the Bakaláři web interface; if any number does not match the web, please open an issue with both values.


---

### 📦 Technical

- Integration version: `v1.8.0`
- Minimum Home Assistant version: `2026.2.3+`
- Library: `async-bakalari-api==0.11.0`
- Previous tag: `v1.7.0`
- Contributors: @schizza

## v1.7.0 - 2026-12-01

### What's New

Version 1.7.0 is released shortly after 1.6.4, which followed six months without a release. Anyone jumping straight to 1.7.0 gets both sets of changes, so a recap of 1.6.4 is included below.

### ✨ New Features

- The school list now refreshes. Previously it was downloaded once during initial setup and used forever, so a school that moved to a new server stayed in the list with its old address and a newly added child silently returned no data. Now the list refreshes when opening settings if it is older than 30 days, and the settings menu has a new action "Refresh school list from server". If the server does not respond, the existing list is kept; only a complete response is saved, so an outage in one city will not overwrite a working cache. Existing installations will refresh the list the first time settings are opened. (#113, fixes #104, supersedes #105 by @jankryh) @schizza

### 🐛 Bug Fixes

- Changing a child's school now requires logging in again. Previously, changing the school saved the new server address but kept the tokens from the old server, so the child returned no data. Now the flow continues with login on the new server after selecting a new school, and nothing is saved until login succeeds. Adding a child and changing a school share a single login step. (#114, supersedes #102 by @jankryh) @schizza

### 🧹 Refactoring / Maintenance

- `async-bakalari-api` 0.10.6 library: `schools_list` reports cities where downloading the school list failed, so the integration can detect an incomplete list. (#113) @schizza
- The Update Changelog workflow can now open a pull request, so `CHANGELOG.md` gets release entries automatically. (#116) @schizza
- Bump version to 1.7.0. (#118) @schizza

### ⏪ 1.6.4 Recap (released 2026-11-30)

- Entities are no longer briefly unavailable every hour. Token refresh previously triggered a full integration reload; now tokens are stored in config data and the integration only restarts on an actual settings change. Saved credentials are migrated automatically on update. (#109, fixes #45 and #108) @sairon
- The integration can once again be installed on Home Assistant 2026.2.3 through 2026.5.x. `async-bakalari-api` 0.10.5 restored minimum dependency versions for `aiohttp` and `orjson` to match HA's pins; 0.10.3 and 0.10.4 could not be installed there. Routine token refreshes are no longer logged as WARNING. (#111) @schizza
- CI installs the library the same way Home Assistant does, under its `package_constraints.txt`. (#111) @schizza

Full release notes: https://github.com/schizza/bakalari-ha/releases/tag/v1.6.4


---

### 📦 Technical

- Integration version: `v1.7.0`
- Minimum Home Assistant version: `2026.2.3+`
- Library: `async-bakalari-api==0.10.6`
- Previous tag: `v1.6.4`
- Contributors: @schizza (1.6.4 also @sairon)

## v1.6.4 - 2026-11-30

### What's New

### 🐛 Bug Fixes

- Entities are no longer briefly unavailable every hour. Token refresh previously triggered a full integration reload; now tokens are stored in config data and the integration only restarts on an actual settings change (adding, editing, or removing a child). Saved credentials are migrated automatically on update. (#109, fixes #45 and #108) @sairon
- The integration can once again be installed on Home Assistant 2026.2.3 through 2026.5.x. `async-bakalari-api` 0.10.5 restores minimum dependency versions for `aiohttp` and `orjson` to match HA's pins; 0.10.3 and 0.10.4 could not be installed there. (#111) @schizza

### 🧹 Refactoring / Maintenance

- `async-bakalari-api` 0.10.5 also stopped logging routine token refreshes at WARNING level. (#111) @schizza
- CI installs the library the same way Home Assistant does, under its `package_constraints.txt`, so an incompatible requirement fails CI instead of silently upgrading packages. Pinned `ruff` and `basedpyright` versions. (#111) @schizza
- Bump version to 1.6.4, fix `bump-my-version` config and release notes footer. (#112) @schizza


---

### 📦 Technical

- Integration version: `v1.6.4`
- Minimum Home Assistant version: `2026.2.3+`
- Library: `async-bakalari-api==0.10.5`
- Previous tag: `v1.6.3`
- Contributors: @sairon, @schizza

## Changelog

## 1.6.2

## 🐛 Bug Fixes

**Fix school year bounds (#97) @schizza**

- Fixed an issue getting the school year start date for Noticeboard and Messages

**Fixed issue when cached schools will hang initialization. (#98) @schizza**

- Fixed an issue where component initialization could hang on the loading screen

## 1.6.1

## 🐛 Bug Fixes

**Fixed fetching date in noticeboard funct. (#93) @schizza**

- fixed a date bug when fetching data for Noticeboard

## 1.6.0

## ✨ New Features

**Add noticeboard support to Bakalari integration (#91) @schizza**

- added Noticeboard feature
- `Noticeboard` fetches the same data from servers as `Komens`, so the Messages card in the frontend can be used to display the data

## v1.5.0

## ✨ New Features

**Mark messages as read, improve logging (#88) @schizza**

- added API endpoint to sign marks `message_mark_as_read`
- added ability to sign a mark / marks
- marks are automatically signed on the school server when `service_call makr_seen` is called

## 🐛 Bug Fixes

- fixed duplicate logger entries
- `log format` now also shows the calling function

## 🧹 Refactoring / Maintenance

**Refactors Bakalari client handling (#89) @schizza**

- centralized `BakalariClient` at the `async_setup_entry` level
- created a single shared `BakalariClient` instance to avoid creating duplicate instances for each child
- `BakalariClient` is shared across all coordinators

## v1.4.1

## 🐛 Bug Fixes

**Refactor mark signing to refresh coordinator on success** (#87) @schizza

- fixed an issue where a failed `service_call` from the API flooded the coordinator with refresh requests

## v1.4.0

## ✨ New Features

- **Introduce `confirmed` filed to marks** (#83) @schizza
  - introduces a new feature for signing marks
  - new attribute on marks - `confirmed`, indicating whether the message is read
  

## 🧹 Refactoring / Maintenance

- **Bump API version to 0.9.0** (#84) @schizza
  
  - bumped API endpoint version to 0.9.0
  
- **Refactor Bakalari integration to separate coordinators** (#82) (#80) @schizza
  
  - Split the shared coordinator into dedicated coordinators for each module
  - the list of children is now shared across all entities via `ChildrenIndex`
  - Updated `async_setup_entry` for each coordinator separately
  - `Calendar` now uses its own coordinator and caches data from it
  - Removed direct API calls from the calendar; data is now consumed from the coordinator
  - Each coordinator now has its own update interval
  - Migrated entities, sensors, websocket, and services to the new coordinators
  


---

## 📦 Technical

- Integration version: `v1.4.0`
- Requires API version `0.9.0+`
- Minimum Home Assistant version: `2025.9+`
- Previous tag: `v1.3.1`
- Contributors: @schizza

## v1.3.1

## ✨ New Features

- Added sensors for individual subjects
  
  - The original `all-marks` sensor now only holds metadata for mark sensors for use in Lovelace
  - each `Subject` sensor now has its own metadata and holds all marks for that subject
  - the `Subject` sensor reports the total number of marks as `native_value`
  - removed the limit of the last 30 marks per subject
  
- New `snapshot` API for marks
  
  - mark aggregation: overall statistics (counts, average, weighted average) and detailed breakdown by subject.
  - Helper attributes for easier use of aggregated data.
  - Dynamic creation of sensors for individual subjects based on available data from `Bakaláři`
  
- Simplified API calls by removing the generic `_api_call` function and using direct calls to `async_bakalari_api.`
  

## 🐛 Bug Fixes

- handled `unique_id` generation
- fixed an issue where sensors were only generated for the last child in the list
- updated the aggregation function to use already fetched data and avoid calling `get_items_for_child` again

## 🧹 Refactoring / Maintenance

- Replaced multiple async calls with a single call to fetch marks (faster and more reliable)
  
- Reworked internal mark processing to better support aggregations and derived data
  
- Coordinator update tracking: when new subjects appear, sensors are added automatically without needing a full reload
  
- Removed obsolete code related to the original sensor initialization
  
- added `basedpyright` to CI checks and local `make all` checks
  
- reworked mark aggregation handling in child entities, renamed and moved the aggregation function for a cleaner and more maintainable code structure.
  
- improved calendar event handling with consistent timezone handling
  
- handled edge cases where an event's end time was missing. Start time is used as the default value
  
- added `unit_tests` to verify `api_calls`
  
  - proper behavior when the library is missing
  - authentication errors
  - general errors
  - `lock` serialization
  
- log messages now include the module and class name, making output clearer and easier to trace
  


---

## 📦 Technical

- Integration version: `v1.3.0`
- Minimum Home Assistant version: `2025.9+`
- Previous tag: `v1.2.0`
- Contributors: @schizza

## v1.2.0

## ✨ New Features

- Enhances marks data and adds sensors (#71) @schizza
  - Added an all-marks sensor for a child, added per-subject aggregation
  

## 🧹 Refactoring / Maintenance

- bump API version to 0.6.0


---

## 📦 Technical

- Integration version: `v1.2.0`
- Requires API version `0.6.0+`
- Minimum Home Assistant version: `2025.9+`
- Previous tag: `v1.1.0`
- Contributors: @schizza

## v1.1.0

## ✨ New Features

- Migrate all sensors under `coordinator` (#67)
  Refactored sensors to use only the coordinator for data management.

This change improves data consistency and reduces redundant API calls by centralizing data fetching and caching.
Added support for `Messages` and `Timetable` to the coordinator
Added support for migrating unique IDs to a new format based on config entry ID and child key.

## 🐛 Bug Fixes

**Sensor name** (#68) @schizza

- Updates sensor names to include the child's shortened name.
  This change improves clarity and makes it easy for users to distinguish sensors for each child when multiple children are configured.

**Fixes translations** (#66) @schizza

- Fixes Czech translations

**Fixes usage of deprecated time function** (#65) @schizza

- The `time.time` function was marked as deprecated and replaced with calling `time()` without the module name prefix.

**Improves authentication and logging** (#64) @schizza

- Improves authentication handling to prevent multiple reauthorization requests and improves logging for easier debugging.
  - Adds a lock to prevent concurrent reauthorization requests for the same child.
  - Introduces state management for reauthorization requests, tracking when re-login was requested.
  - Updates log levels to "debug" for less verbose output under normal conditions and makes log messages clearer.
  

**Improves authentication and sensor naming** (#63) @schizza

- Adds a reauthorization process for when credentials expire.
- Improves sensor names by adding child information for greater clarity.
- Updates sensor configuration for greater consistency.

## 🧹 Refactoring / Maintenance

**Improves Bakalari API handling and reauthentication** (#62) @schizza

- Refactors the Bakaláři integration to improve API handling and token management.
  - Implements a central wrapper for API calls that ensures proper authentication and error handling.
    - Introduces a reauthorization process and a mechanism to reset the token on authentication issues.
    - Migrates API endpoints to the new wrapper for unified error and authentication handling
    
  


---

## 📦 Technical

- Integration version: `v1.1.0`
- Requires API version `0.5.0+`
- Minimum Home Assistant version: `2025.9+`
- Previous tag: `v1.0.0`
- Contributors: @schizza

## 1.0.0

## ✨ New Features

**`DeviceRegistry` implementation** (#60) @schizza

- Added `Device Registry` support for the Bakaláři component – creates a device for each child account and exposes library versions.
  
- introduces new notification services - newly received marks, triggering data refresh, etc.
  
- Added WebSocket API for fetching marks and updates version handling.
  
- Fixes https://github.com/schizza/bakalari-ha/issues/46
  
- Added mark sensors using data from the coordinator (for now only the last received mark)
  
- Implements new sensors to display new and latest marks for each child
  
- Old sensors remain for backward compatibility and will be removed in a future update after migration is complete.
  

## 🧹 Refactoring / Maintenance

**Split sensors into separate files:**

- Improves code organization and maintainability.
- Preserves backward compatibility by keeping old entities.


---

## 📦 Technical

- Integration version: `v1.0.0`
- Requires API version: `0.5.0`
- Minimum Home Assistant version: `2025.9+`
- Previous tag: `v0.1.1`
- Contributors: @schizza

## 0.1.1

## ✨ New Features

Timetable support `Timetable module`

- Added option in the API to download the actual and permanent timetable.

## Breaking changes

Lovelace cards moved to their own repository  (schizza/bakalari-ha-frontend)

- removed www/bakalari-cards.js
- Lovelace cards are now installed via HACS from their own repository

## 🐛 Bug Fixes

- the `timetable_actual` function fetches in today +- 7 days mode (effectively 3 weeks of timetable)

## 🧹 Refactoring / Maintenance

- Fix: ZIP file structure for release
  
- Chore/download counts (#34) (#35) @schizza
  
  - Enable zip_release for Bakaláři HA
  - Add GitHub Actions workflow for ZIP asset release
  

Added download badges for total and latest releases.

- Add commitish and filter-by-commitish options
- Update release drafter configuration for versioning
- Add commitish and filter-by-commitish to workflow
- Add initial changelog file
- Add workflow to update CHANGELOG on release


---

## 📦 Technical

- Integration version: `v0.1.1`
- Minimum Home Assistant version: `2025.9+`
- Previous tag: `v0.1.0`
- Contributors: @schizza
