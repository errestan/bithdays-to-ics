# birthdays-to-ics

Creates an `.ics` calendar file of birthdays for a single year from a CSV of contacts. Run it each December and import the result into your calendar, so new and deleted contacts are picked up every year.

## Install

Requires Python 3.9 or later. From the project folder:

```
python -m venv .venv
source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install .
```

## Use

```
birthdays-to-ics
birthdays-to-ics --year 2028 --input contacts.csv --output family.ics
birthdays-to-ics --remind 1w --remind 0d
```

| Option | Meaning | Default |
| --- | --- | --- |
| `-y`, `--year` | Year to generate | Next year in December, otherwise this year |
| `-i`, `--input` | CSV file to read | `birthdays.csv` |
| `-o`, `--output` | `.ics` file to write (replaced if it exists) | `birthdays_YEAR.ics` |
| `-r`, `--remind` | Add a 09:00 reminder this long before each birthday: `0d` (on the day), `1d`, `1w` and so on. Repeat it for more than one. | No reminders |

## CSV format

Columns are separated by semicolons, and dates are written `YYYY-MM-DD`. The `note` column is optional and becomes the event description. See [example.csv](example.csv).

```
name;birthdate;note
Alex Example;1990-05-14;Likes chocolate cake
Sam Sample;1988-02-29;
```

Rows with no name, an invalid date or a repeated contact are skipped and reported.

## Good to know

- **Re-importing:** each birthday keeps the same event ID every time you run the script, so calendars that match on ID can update events instead of duplicating them. Changing a contact's name or birthdate changes the ID.
- **Deleted contacts:** importing never removes events. A contact deleted partway through a year stays in your calendar until you delete the event.
- **Reminders:** your calendar app may not apply its default notifications to imported events (Proton Calendar doesn't), so use `--remind` if you want them. Some apps also ignore reminders in imported files, so check one event after your first import.
- **29 February:** birthdays fall on 1 March in non-leap years.

## Run the tests

```
pip install -e ".[dev]"
pytest
```
