# Bakaláři for Home Assistant

Messages, timetable, marks, absence, homework and school events from the Czech school system Bakaláři, in Home Assistant.

![School dashboard: progress lines, timetable, events and messages](docs/images/dashboard.png)

**Want this dashboard? Follow the [step-by-step guide](examples/dashboard/README.md).**

This is a personal fork of [schizza/bakalari-ha](https://github.com/schizza/bakalari-ha), built on
[async-bakalari-api3](https://github.com/schizza/async-bakalari-api3). What it adds:

- **Messages:** each new one is reported exactly once, also after a restart. Confirm them with `bakalari.confirm_message`,
  write to a teacher with `bakalari.send_message`.
- **Absence:** send an excuse note with `bakalari.send_absence`.
- **School events:** two calendars per child (their own events, whole-school events), with a filter for the after-school club
  and teachers.
- **Timetable:** three weeks ahead.
- **Dashboard:** the cards in the pictures.

The integration's own settings, entity names and some cards are in Czech. This page gives the English meaning.

| Marks and absence | Lesson details | Phone |
| --- | --- | --- |
| ![Marks and absence cards](docs/images/marks.png) | ![Details of a lesson](docs/images/lesson.png) | ![Dashboard on a phone](docs/images/phone.png) |

Names in the pictures are blurred.

## Installation

1. In the Marketplace (formerly HACS): **⋮ → Custom repositories**, add `https://github.com/MrDandas/bakalari-ha`, type **Integration**.
   If you have the original version by `schizza`, remove it first, the two can't be installed together.
2. Install **Bakaláři** and restart Home Assistant.
3. **Settings → Devices & services → Add integration → Bakaláři**.
4. Add each child in the integration's settings: **Configure → `Přidat nové dítě`** (Add new child), pick the school and log in.
5. Optional: **Configure → `Filtr akcí`** (Event filter) for the after-school club and teachers.

## Single Integration Entry

The integration is a single "hub" to which all children and schools belong.
It can only be added once; Home Assistant will reject another attempt.
If you have multiple entries from before, a warning will appear in **Settings → Repairs**.
The `bakalari.*` services only work with the first configured entry; children from other entries do not exist for them.
Add children from other entries via **Configure → `Přidat nové dítě`** (Add new child) into one entry and remove the remaining entries.

## Sensors

- Messages (`Zprávy` [Messages])
  - this sensor holds the messages of this school year
  - messages can be signed directly in the Frontend

- Noticeboard (`Nástěnka` [Noticeboard])
  - the `Nástěnka` sensor downloads pinned messages on the noticeboard
  - the data is the same as regular messages, just downloaded from a different endpoint
  - to display the noticeboard in `Lovelace`, use the messages card with the sensor set to `Nástěnka`

- Timetable (`Rozvrh` [Timetable])
  - this sensor holds the timetable from last week to three weeks ahead

- `Absence` (Absence)
  - the `Absence` sensor downloads the child's absence from the `absence/student` endpoint
  - the state is the overall percentage of missed lessons for the school year, calculated from the subject breakdown
  - if the school does not provide a subject breakdown (`ShowAbsencePercentage` permission), the state is `unknown` and lesson counts remain available in attributes
  - on new or changed absence, the `bakalari_new_absence` event is fired

- Marks (`Známky` [Marks])
  - each subject has its own sensor
  - marks can be signed - either individually for each mark or in bulk in the Lovelace card header\
  an unsigned mark shows a clickable signature icon.
  - the original `all_marks` sensor only holds metadata for the Lovelace card
  - all marks are downloaded, not just the latest 30
  - marks are aggregated per-subject and per-child
  - a new mark fires the `bakalari_new_mark` event, for example for a phone notification
  - marks can be signed with the `bakalari.sign_all_marks` service

Example metadata in the `Všechny známky` (All marks) sensor

```yaml
friendly_names:
  - Český jazyk a literatura
  - Matematika
  ...
mapping_names:
  "2":
    name: Český jazyk a literatura
    abbr: ČJ
  "10":
    name: Matematika
    abbr: M
sensor_map:
  "2": >-
    sensor.bakalari_...._znamky_cj_anna
  "10": >-
    sensor.bakalari_...._znamky_m_anna
summary:
  wavg: "1.22"
  avg: "1.16"
  subjects: "8"
  total_marks: "105"
  total_point_marks: "0"
  total_non_point_marks: "105"
```

## Annotated Marks (is_new) and Events

- Each mark is annotated with the `is_new` flag during processing. It is `true` if the combination (child, mark id) was not yet in the integration's internal cache.
- Sensors use this flag to calculate the number of new marks and per-subject aggregations.
- The "seen" cache is in-memory. After an HA restart, newly loaded marks are temporarily considered new until the integration evaluates them and fires events. If you need persistent behavior across restarts, use automations (see below) and/or future persistence.

### `bakalari_new_mark` Event

- When a new mark appears, the integration fires the `bakalari_new_mark` event on the Event Bus.
- The payload contains mark attributes according to Bakaláři (e.g., `id`, `date`, `subject_id`, `subject_abbr`, `subject_name`, `caption`, `theme`, `mark_text`, `is_points`, …).

### Automation Example (New Mark Notification)

```yaml
alias: Bakaláři – new mark (notification)
description: Send push notification on new mark
mode: parallel
trigger:
  - platform: event
    event_type: bakalari_new_mark
condition: []
action:
  - service: notify.mobile_app_phone
    data:
      title: "New mark – {{ trigger.event.data.subject_abbr or trigger.event.data.subject_name }}"
      message: >-
        {{ (trigger.event.data.date | as_datetime).strftime('%-d. %-m. %Y') if trigger.event.data.date else '' }}
        {{ trigger.event.data.caption or 'Mark' }}:
        {{ trigger.event.data.mark_text }}
      data:
        url: /lovelace/bakalari
```

## Message Events (Komens)

- On a new message, the `bakalari_new_message` event is fired; on a new noticeboard post, `bakalari_new_noticeboard_message`. Each message is reported once.
- The list of already reported messages survives an HA restart. Messages that arrived while HA was not running are reported after startup.
- The first successful download (including for a child added later) only remembers existing messages.
- It checks every 30 minutes between 6:00 and 20:00. Outside these hours, the server is not called, not even via `bakalari.refresh_messages`. Exceptions are HA startup and integration reload.
- When the download fails, the sensor is `unavailable` (previously it showed 0 messages).

Payload:
```yaml
child_key: <composite child key>
child_name: <child name>
message:
  mid: "<message id>"
  title: "<subject>"
  text: "<HTML>"
  text_plain: "<text without HTML, preserving line breaks and links>"
  sender: "<sender>"
  sent: "2026-10-05"
  sent_at: "2026-10-05T14:30:00+02:00"
  read: false
  needs_confirm: false   # true = teacher is waiting for confirmation
  attachments: [{ id: "<id>", name: "<file>" }]
```

Automation example (notification):
```yaml
alias: Bakaláři – new message (notification)
mode: parallel
trigger:
  - platform: event
    event_type: bakalari_new_message
action:
  - service: notify.mobile_app_phone
    data:
      title: "New message – {{ trigger.event.data.message.title }}"
      message: "{{ trigger.event.data.message.text_plain }}"
      data:
        url: /lovelace/bakalari
```

## Absence Events

- On each absence download, the integration compares lesson counts per day with the previous download.
- For each day where the counts changed or which is new and has non-zero absence, the `bakalari_new_absence` event is fired.
- The first download after HA startup only populates the cache; history is not reported as new.

Payload:
```yaml
child_key: <composite child key>
day:
  date: "2024-03-07"
  unsolved: 2
  ok: 0
  missed: 0
  late: 0
  soon: 0
  school: 0
  distance_teaching: 0
  absent: 2
previous: null   # or previous counts for the same day if they changed
```

Automation example (notification):
```yaml
alias: Bakaláři – new absence (notification)
mode: parallel
trigger:
  - platform: event
    event_type: bakalari_new_absence
action:
  - service: notify.mobile_app_phone
    data:
      title: "Absence {{ trigger.event.data.day.date }}"
      message: >-
        Excused {{ trigger.event.data.day.ok }}, unexcused {{ trigger.event.data.day.missed }},
        unsolved {{ trigger.event.data.day.unsolved }}, late arrivals {{ trigger.event.data.day.late }}
```

## Homework

- Homework is displayed as a to-do list `todo.Úkoly - <child>` (`Úkoly` [Homework]). A standard `todo-list` card is enough; no custom card is needed.
  - Item: `<subject>: <assignment>`, due date, teacher and note in the description.
  - Checking it marks the homework as done in Bakaláři; unchecking marks it as not done. The text, due date, or description cannot be edited.
- Homework assigned or due in the last 7 days and newer is loaded. You can change the number of days (0 to 365) in the integration settings via **Configure → `Nastavení domácích úkolů` → `Počet dní zpět`** (Homework settings → Days back). The setting applies to all children in this integration entry. A value of 0 loads homework from today onwards. Older homework disappears from the list, both done and undone.
- When new homework appears, the `bakalari_new_homework` event is fired. The first load after HA startup does not fire the event.

```yaml
type: todo-list
entity: todo.bakalari_ukoly_anna
```

Event payload:
```yaml
child_key: <composite child key>
homework: <homework, see `homeworks` attribute of the `Úkoly` sensor>
```

Marking homework as done from an automation:
```yaml
service: todo.update_item
target:
  entity_id: todo.bakalari_ukoly_anna
data:
  item: "<homework id>"
  status: completed
```

## Services

- `bakalari.mark_as_seen`
  - Parameters: `mark_id` (required), `child_key` (optional – if omitted, the first child is used).
  - Description: Marks a mark as "seen" and suppresses reporting it again as new.

- `bakalari.sign_all_marks`
  - Parameters: `child_key` (required), `subjects` (required, list of subject ids).
  - Description: Signs the marks of the given subjects.

- `bakalari.refresh`
  - Description: Immediately refreshes mark data (otherwise runs on its interval).

- `bakalari.mark_message_as_seen`
  - Parameters: `message_id` (required), `child_key` (optional).
  - Description: Marks a message as read on the server. If the server rejects it, the service fails with an error.

- `bakalari.confirm_message`
  - Parameters: `message_id` (required), `child_key` (optional).
  - Description: Confirms a message that requires confirmation and verifies that the server actually has it confirmed. Otherwise fails with an error. Repeated confirmation is harmless.

- `bakalari.send_absence` (returns response, `response_variable`)
  - Parameters: `command` (e.g. `18.12. 7:00-8:40 Logopedie`, `zítra` (tomorrow), `18.12.-19.12.`), or `start` + `end` (+ `reason`);
    `today` (the day the command was written), `confirm` (default `false` = preview only), `child_key` (optional).
  - No time = whole day (00:00:00–23:59:59), no reason = "Rodinné důvody" (family reasons). Sent to the default teacher for excuse notes.
  - Response: `status` = `draft` | `sent` | `unknown` | `refused`, `message`, `child`, `teacher`, `start`, `end`, `whole_day`,
    `reason`, `summary`. `sent` only when the server shows it in sent items; `unknown` = check the app, it is not resent automatically.
    Overlap with an already sent excuse note = `refused`. Error = nothing was sent.

- `bakalari.send_message` (returns response, `response_variable`)
  - Sends a message (Komens) to one teacher, never to a group or everyone. Parameters: `to` (name or part of it, even without diacritics; must
    match exactly one), `title`, `text`, `confirm` (default `false` = preview only), `child_key` (optional).
    To send, the full name as returned by the preview in `teacher` is required.
  - Response: `status` = `draft` | `sent` | `unknown` | `refused` (same meaning as for excuse notes), `teacher` (full name), `message`,
    `child`, `title`, `text`. Same message a second time within 10 minutes = `refused`.

- `bakalari.refresh_events`
  - Description: Immediately loads the event schedule (otherwise every 3 hours during the day). Calendars "School events" (events of their class, their own, and
    after-school club) and "School-wide events" (events without a class). Events only for other classes are not shown. The class is read from the account;
    a change (1.A -> 2.A) fires the `bakalari_class_changed` event (`child_key`, `child_name`, `old`, `new`).

- `bakalari.refresh_messages`
  - Description: Immediately refreshes message data.

- `bakalari.refresh_timetable`
  - Description: Immediately refreshes timetable data.

- `bakalari.refresh_absence`
  - Description: Immediately refreshes absence data.
- `bakalari.refresh_homeworks`
  - Description: Immediately refreshes homework.

Call examples:
```yaml
service: bakalari.mark_as_seen
data:
  mark_id: "m123"
  child_key: "john.doe@school|12345"
```

```yaml
service: bakalari.mark_message_as_seen
data:
  message_id: "msg-abc"
```

## WebSocket API

Use in Dev Tools → WebSocket, or from custom frontend cards.

- `bakalari/get_marks`
  - Payload: `config_entry_id` (string), `child_key` (optional), `limit` (optional, default 50)
  - Result: `{ "items": [ ... ] }` – flat list of marks with `is_new`.

- `bakalari/get_messages`
  - Payload: `config_entry_id` (string), `child_key` (optional), `limit` (optional, default 50)
  - Result: `{ "items": [ ... ] }` – list of messages with `is_new`.

- `bakalari/get_timetable`
  - Payload: `config_entry_id` (string), `child_key` (optional), `limit` (optional, default 3)
  - Result: `{ "items": [ ... ] }` – list of timetable weeks in this order: this week, 1, 2 and 3 weeks ahead, last week.

- `bakalari/get_absence`
  - Payload: `config_entry_id` (string), `child_key` (optional)
  - Result: `{ "absence": { ... } }` – snapshot of the child's absence (see data model below), percentages as fractions (0.18 = 18%).

Example request/response:
```json
{ "id": 1, "type": "bakalari/get_marks", "config_entry_id": "<entry_id>", "limit": 25 }
```
```json
{ "id": 1, "type": "result", "success": true, "result": { "items": [ /* ... */ ] } }
```

## Polling Intervals

- Marks: key `scan_interval` (seconds), default 900 s. Runs with ±10% jitter to reduce spikes.
- Messages and noticeboard: keys `scan_interval_messages` and `scan_interval_noticeboard` (seconds), default 1800 s. Also with ±10% jitter. Only between 6:00 and 20:00.
- Timetable: key `scan_interval_timetable` (seconds), default 21600 s (6 h). Also with ±10% jitter.
- Absence: key `scan_interval_absence` (seconds), default 3600 s. Also with ±10% jitter.
- Homework: key `scan_interval_homeworks` (seconds), default 3600 s. Also with ±10% jitter.

Notes:
- Intervals are applied per coordinator. If keys are not present in options, default values are used.
- After manually calling `refresh*` services, the next cycle is scheduled again according to the interval.

## Lovelace cards

The dashboard in the pictures uses our [own cards](examples/dashboard/README.md) and the card pack
[bakalari-ha-frontend](https://github.com/schizza/bakalari-ha-frontend). To install just the card pack:

- in the Marketplace, add the repository `https://github.com/schizza/bakalari-ha-frontend`
  - type: `Dashboard`
  - install the latest version
  - then you can add a custom card to Lovelace according to the desired type
    - Messages `type: custom:bakalari-messages-card`

## Overview of Sensors and Attributes

Below is a brief overview of the created entities and their states/attributes.

- New marks – `sensor.Nové známky - <child>` (`Nové známky` [New marks])
  - State: number of new marks (counted by the `is_new` flag on each mark)
  - Attributes:
    - `child_key`: child identifier
    - `recent`: last few marks (each item carries at least: `id`, `date`, `subject_id`, `subject_abbr`, `subject_name`, `caption`, `theme`, `mark_text` or `points_text`, `is_points`, optionally `weight/coef/coefficient`, and especially `is_new`)
    - `total_marks_cached`: how many marks are currently in the coordinator cache

- Last mark – `sensor.Poslední známka - <child>` (`Poslední známka` [Last mark])
  - State: short text "<subject> <mark>", e.g. "M 1"
  - Attributes:
    - `child_key`: child identifier
    - `last`: last mark (same item structure as above)

- Marks by subject – `sensor.Známky <ABBR> - <child>` (dynamically generated per subject)
  - State: number of marks in the given subject
  - Attributes:
    - `child_key`: child identifier
    - `subject_key`: internal subject key (id, abbreviation, or name)
    - `subject`: aggregated statistics for the subject:
      - `count`, `new_count`, `numeric_count`, `non_numeric_count`
      - `avg` (arithmetic average), `wavg` (weighted average)
      - `last_text`, `last_date` (last mark and date)
    - `recent`: recent marks for the given subject (items with the same structure as above)

- Helper index – `sensor.Všechny známky - <child>`
  - State: number of subjects for the given child (total)
  - Attributes:
    - `friendly_names`: list of subject names
    - `mapping_names`: mapping ID → `{ name, abbr }`
    - `sensor_map`: mapping `subject_key` → `entity_id` of the corresponding sensor entity
    - `summary`: summary statistics from the source (e.g. `wavg`, `avg`, `subjects`, `total_marks`, `total_point_marks`, `total_non_point_marks`)

- Messages – `sensor.Zprávy - <child>`
  - State: number of messages in cache
  - Attributes:
    - `child_key`: child identifier
    - `messages`: list of messages (each message is annotated with `is_new`)
    - `total_messages_cached`: number of messages in cache

- Timetable – `sensor.Rozvrh - <child>`
  - State: number of available timetable weeks in cache
  - Attributes: contains summarized timetable information based on available data from the timetable coordinator

- Timetable – calendar entity `calendar.Rozvrh - <child>`
  - Displays individual lessons from last week to three weeks ahead
  - Event properties: `start`, `end`, `summary` (subject), `description` (teacher, groups, topic, changes), `location` (classroom)

- Absence – `sensor.Absence - <child>`
  - State: overall percentage of missed lessons (`%`, sum of `Base` / sum of `LessonsCount` across subjects). `unknown` if the school does not provide a subject breakdown.
  - Attributes:
    - `child_key`: child identifier
    - `excused` (`Ok`), `unexcused` (`Missed`), `unsolved` (`Unsolved`), `late` (`Late`), `soon` (`Soon`), `school` (`School`), `distance_teaching` (`DistanceTeaching`): lesson counts summed across all days
    - `absent_total`: `excused` + `unexcused` + `unsolved`
    - `lessons_total`: total number of taught lessons (sum of `LessonsCount`), `null` without subject breakdown
    - `absences_total`: total number of missed lessons (sum of `Base`), `null` without subject breakdown
    - `percentage_threshold`: threshold from the server in percent (`PercentageThreshold`), `over_threshold`: whether the state reached it
    - `has_subjects`: whether the school provides a subject breakdown
    - `per_subject`: list of `{ name, lessons_count, base, late, soon, school, distance_teaching, percentage }` (percentages)
    - `per_day`: days with non-zero absence `{ date, unsolved, ok, missed, late, soon, school, distance_teaching, absent }`
    - `days_with_absence`: number of items in `per_day`
    - `last_sync_ok`: whether the last download succeeded for all children
- Homework – `sensor.Úkoly - <child>`
  - State: number of current unfinished homework items according to the server (`count-actual`)
  - Attributes:
    - `child_key`: child identifier
    - `homeworks`: list of homework items (`id`, `date_start`, `date_end`, `content`, `notice`, `finished`, `done`, `closed`, `electronic`, `hour`, `school_class`, `group`, `subject`, `teacher`, `attachments`, `is_new`)
    - `total_homeworks_cached`: number of homework items in cache

- Homework – to-do list `todo.Úkoly - <child>`
  - State: number of unfinished homework items in the list
  - Items: see the Homework section

Notes:
- Each mark and message is annotated with the `is_new` flag (for marks, in-memory per child). After an HA restart, new items may temporarily behave as "new" until the first diff runs.
- To suppress "newness", you can use the `bakalari.mark_as_seen` and `bakalari.mark_message_as_seen` services (see above).

## Data Models in Coordinators

You can find these structures in `coordinator.data`. The keys are a stable API for sensors, frontend cards, and automations.

- Marks coordinator
  - `subjects_by_child`: mapping `child_key` → `{ <subject_id>: { id, name, abbr }, ... }`
  - `marks_by_child`: mapping `child_key` → `list[mark]` – already annotated items with `is_new`
  - `marks_flat_by_child`: mapping `child_key` → `list[mark]` – "raw" items (without `is_new`), used for diffing and events
  - `summary`: mapping `child_key` → summary statistics (e.g. `wavg`, `avg`, `subjects`, `total_marks`, `total_point_marks`, `total_non_point_marks`)
  - `school_year`: `{ start: ISO date, end_exclusive: ISO date }`
  - `last_sync_ok`: boolean
  - A `mark` item typically contains: `id`, `date`, `subject_id`, `subject_abbr`, `subject_name`, `caption`, `theme`, `mark_text` or `points_text`, `is_points`, optionally `weight/coef/coefficient`, and in the annotated branch also `is_new`.

- Messages coordinator (Komens)
  - `messages_by_child`: mapping `child_key` → `list[message]` – each message has `is_new`
  - `last_sync_ok`: boolean
  - A `message` item has fields like in the `bakalari_new_message` event + `is_new`.

- Timetable coordinator
  - `timetable_by_child`: mapping `child_key` → `list[week]` – this week, 1, 2 and 3 weeks ahead, last week
  - `permanent_timetable_by_child`: mapping `child_key` → "permanent" timetable (if provided by the school)
  - `timetable_window_dates`: mapping `child_key` → `list[ISO date]` – which days were loaded
  - `last_sync_ok`: boolean

- Absence coordinator
  - `absence_by_child`: mapping `child_key` → snapshot `AbsenceReport.as_dict()` from the library:
    - `percentage_threshold`, `percentage`: fractions (0.18 = 18%), `percentage` is `null` without subject breakdown
    - `over_threshold`, `has_subjects`, `lessons_total`, `absences_total`
    - `totals`: `{ unsolved, ok, missed, late, soon, school, distance_teaching, absent }`
    - `days`: all days `{ date (ISO), unsolved, ok, missed, late, soon, school, distance_teaching, absent }`, oldest first
    - `subjects`: `{ name, lessons_count, base, late, soon, school, distance_teaching, percentage }`
  - `last_sync_ok`: boolean
  - On download failure, the child's last good snapshot is kept so the sensor does not fall back to `unknown`.
- Homework coordinator
  - `homeworks_by_child`: mapping `child_key` → `list[homework]` – sorted by `date_end`, each homework item has `is_new`
  - `active_count_by_child`: mapping `child_key` → number of current unfinished homework items according to the server
  - `last_sync_ok`: boolean
  - `finished` is the "done" flag from the student. `done` and `closed` are set by the teacher.

Recommendations:
- For display, use `marks_by_child` (already contains `is_new`); for deriving new items in automations, rely on the `bakalari_new_mark`, `bakalari_new_message`, and `bakalari_new_absence` events.
- Per-subject aggregation and other statistics for sensors are provided by the `aggregate_marks_for_child` helper and are available in sensor attributes as outlined above.

## Requirements

- Home Assistant `2026.2.3+`
- PyPI: `async-bakalari-api==0.12.1`

## License

MIT