# School dashboard

Progress lines, weekly timetable, your child's events, messages, marks, absence and whole-school events on one page.
You need Home Assistant and your own parent account in Bakaláři. Your login stays in your Home Assistant.

![School dashboard](../../docs/images/dashboard.png)

Menu names below are from the English Home Assistant. The integration's own settings are in Czech, with the meaning in brackets.

## 1. Integration

1. In the Marketplace (formerly HACS), open **⋮ → Custom repositories** and add `https://github.com/MrDandas/bakalari-ha`, type
   **Integration**. Install **Bakaláři** and restart Home Assistant.
   Already have the original version by `schizza`? Remove it in the Marketplace first, the two can't be installed together.
2. **Settings → Devices & services → Add integration → Bakaláři**.
3. On the integration, open **Configure → `Přidat nové dítě`** (Add new child), pick the school and log in.
4. **Configure → `Filtr akcí`** (Event filter): tick `Chodí do družiny` if your child goes to the after-school club, and fill in
   the group number (just the number, e.g. `3`). Teachers are optional. The class is detected automatically.

## 2. Cards

1. In the Marketplace, add `https://github.com/schizza/bakalari-ha-frontend`, type **Dashboard**, and install **Bakaláři Cards**
   (messages, marks and absence).
2. Download [school-cards.js](school-cards.js) and save it to the `www` folder next to `configuration.yaml`.
   If you had to create the `www` folder, restart Home Assistant.
3. **Settings → Dashboards → ⋮ → Resources → Add resource**: URL `/local/school-cards.js?v=1`, type **JavaScript module**.
   Raise the `v` number each time you update the file, otherwise the browser keeps the old one.

## 3. Dashboard

1. **Settings → Dashboards → Add dashboard → New dashboard from scratch**, open it and go to
   **pencil → ⋮ → Raw configuration editor**.
2. Paste [dashboard.yaml](dashboard.yaml) and replace the six entity names with yours. You'll find them in **Settings → Devices &
   services → Bakaláři → Entities**. They end like this (with your child's name instead of `anna`):

   | Card | Entity |
   | --- | --- |
   | Timetable | `sensor.…_rozvrh_anna` (the sensor, not the calendar with the same name) |
   | Child's events | `calendar.…_school_events_anna` |
   | Messages | `sensor.…_zpravy_anna` |
   | Marks | `sensor.…_vsechny_znamky_anna` |
   | Absence | `sensor.…_absence_anna` |
   | Whole-school events | `calendar.…_school_wide_events_anna` |

## Good to know

- Click a lesson or an event for details. Unread messages are highlighted; the signature icon marks a message as read, in Bakaláři too.

  ![Details of a lesson](../../docs/images/lesson.png)
- During holidays and weekends the timetable shows the next school week.
- The first half ends on the last Thursday of January and the school year on 30 June. If that's wrong for your year, add
  `half_end: "2027-01-28"` and `year_end: "2027-06-30"` to `school-progress-card`.
- Subject colours are at the top of `school-cards.js` (`HUES`).
- After-school club events without a group are shown to everyone, because schools sometimes enter them that way.
- Subject names, events and messages come from the school, and the texts inside the messages, marks and absence cards from the
  card pack, so they're in Czech.
