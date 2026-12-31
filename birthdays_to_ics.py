"""Create an .ics calendar file of birthdays for a single year from a CSV of contacts."""
import argparse
import csv
import datetime
import re
import sys
import uuid
import warnings

import arrow
from ics import Calendar, Event
from ics.alarm import DisplayAlarm

DEFAULT_INPUT = 'birthdays.csv'
CSV_DELIMITER = ';'
DATE_FORMAT = '%Y-%m-%d'
REMINDER_HOUR = 9  # reminders go off at 09:00
REQUIRED_COLUMNS = ('name', 'birthdate')


def default_year(today=None):
    """Return next year in December, otherwise the current year."""
    today = today or datetime.date.today()
    return today.year + 1 if today.month == 12 else today.year


def warn(message):
    print(message, file=sys.stderr)


def read_birthdays_from_csv(file_path, csv_delimiter=CSV_DELIMITER, date_format=DATE_FORMAT):
    """Read contacts, skipping (and reporting) rows that are unusable or repeated."""
    birthdays = []
    seen = set()

    # utf-8-sig also copes with the marker Excel adds to the start of CSVs
    with open(file_path, newline='', encoding='utf-8-sig') as csvfile:
        reader = csv.DictReader(csvfile, delimiter=csv_delimiter)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(
                f"{file_path} has no column named {' or '.join(missing)} "
                f"(columns must be separated by '{csv_delimiter}')"
            )

        for row in reader:
            name = (row['name'] or '').strip()
            raw_date = (row['birthdate'] or '').strip()

            if not name:
                warn(f"Skipped line {reader.line_num}: no name")
                continue
            try:
                birthdate = datetime.datetime.strptime(raw_date, date_format).date()
            except ValueError:
                warn(f"Skipped line {reader.line_num}: {name}, bad date '{raw_date}'")
                continue
            if (name, birthdate) in seen:
                warn(f"Skipped line {reader.line_num}: {name} is a duplicate")
                continue
            seen.add((name, birthdate))

            birthdays.append({
                'name': name,
                'birthdate': birthdate,
                'note': (row.get('note') or '').strip(),
            })

    return birthdays


def birthday_in_year(birthdate, year):
    """Return the birthday in the given year, using 1 March for 29 February if needed."""
    try:
        return birthdate.replace(year=year)
    except ValueError:
        return datetime.date(year, 3, 1)


def birthday_uid(name, birthdate, year):
    """Return an ID that is the same on every run, so re-imports can be matched.

    Changing this format would make calendars treat existing birthdays as new events.
    """
    key = f"birthday|{name}|{birthdate.isoformat()}|{year}"
    return f"{uuid.uuid5(uuid.NAMESPACE_URL, key)}@birthdays"


def create_reminder(event_name, days_before):
    """Create a reminder for REMINDER_HOUR, the given number of days before the birthday."""
    when = {0: 'today', 1: 'tomorrow'}.get(days_before, f'in {days_before} days')
    # Triggers count from the start of the event, which is midnight for an all-day event
    trigger = datetime.timedelta(hours=REMINDER_HOUR) - datetime.timedelta(days=days_before)
    return DisplayAlarm(trigger=trigger, display_text=f'{event_name} is {when}')


def create_birthday_events(birthdays, year, reminders=()):
    """Create one all-day event per person, leaving out anyone born after the given year.

    reminders lists how many days before each birthday to add a reminder.
    """
    events = []

    for person in birthdays:
        birthdate = person['birthdate']
        if birthdate.year > year:
            continue

        event = Event()
        event.uid = birthday_uid(person['name'], birthdate, year)
        event.name = f"{person['name']}'s birthday"
        event.begin = birthday_in_year(birthdate, year)
        event.make_all_day()
        event.created = arrow.utcnow()  # written as DTSTAMP, which the .ics standard requires
        if person['note']:
            event.description = person['note']
        for days_before in sorted(set(reminders), reverse=True):
            event.alarms.append(create_reminder(event.name, days_before))

        events.append(event)

    return events


def create_ical_file(events, file_path):
    calendar = Calendar(events=events)
    # newline='' keeps the line endings the .ics standard requires on Windows
    with open(file_path, 'w', encoding='utf-8', newline='') as f, warnings.catch_warnings():
        # ics 0.7 triggers its own FutureWarning when it writes reminders
        warnings.filterwarnings('ignore', category=FutureWarning, module='ics')
        f.writelines(calendar.serialize_iter())


def year_argument(value):
    try:
        year = int(value)
    except ValueError:
        year = 0
    if not 1900 <= year <= 9999:
        raise argparse.ArgumentTypeError(f"'{value}' is not a four-digit year from 1900 onwards")
    return year


def reminder_argument(value):
    """Convert '0d', '3d' or '1w' to a number of days."""
    match = re.fullmatch(r'([0-9]{1,3})([dw])', value.strip().lower())
    if not match:
        raise argparse.ArgumentTypeError(
            f"'{value}' is not a reminder time (use days or weeks, such as 0d, 1d or 1w)")
    return int(match[1]) * (7 if match[2] == 'w' else 1)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(prog='birthdays-to-ics', description=__doc__)
    parser.add_argument('-y', '--year', type=year_argument,
                        help='year to generate (default: next year in December, otherwise this year)')
    parser.add_argument('-i', '--input', default=DEFAULT_INPUT,
                        help='CSV file to read (default: %(default)s)')
    parser.add_argument('-o', '--output',
                        help='.ics file to write (default: birthdays_YEAR.ics)')
    parser.add_argument('-r', '--remind', type=reminder_argument, action='append', default=[],
                        metavar='TIME',
                        help='add a 09:00 reminder this long before each birthday, such as 0d '
                             '(on the day), 1d or 1w; repeat for more than one (default: none)')
    args = parser.parse_args(argv)

    if args.year is None:
        args.year = default_year()
    if args.output is None:
        args.output = f'birthdays_{args.year}.ics'
    return args


def main(argv=None):
    args = parse_args(argv)
    try:
        birthdays = read_birthdays_from_csv(args.input)
        events = create_birthday_events(birthdays, args.year, args.remind)
        create_ical_file(events, args.output)
    except (OSError, ValueError) as error:
        warn(f"Error: {error}")
        return 1

    print(f"Wrote {len(events)} birthdays to {args.output}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
