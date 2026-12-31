import datetime

import pytest
from ics import Calendar

import birthdays_to_ics as b

ZOE = {'name': 'Zoë', 'birthdate': datetime.date(2000, 2, 29), 'note': 'likes cake'}
LUKASZ = {'name': 'Łukasz', 'birthdate': datetime.date(1955, 12, 31), 'note': ''}


@pytest.fixture
def write_csv(tmp_path):
    def write(text, encoding='utf-8'):
        path = tmp_path / 'contacts.csv'
        path.write_text(text, encoding=encoding)
        return path
    return write


# --- Choosing the year ---

@pytest.mark.parametrize('today, expected', [
    (datetime.date(2026, 1, 1), 2026),
    (datetime.date(2026, 11, 30), 2026),
    (datetime.date(2026, 12, 1), 2027),
    (datetime.date(2026, 12, 31), 2027),
])
def test_default_year(today, expected):
    assert b.default_year(today) == expected


# --- Reading the CSV ---

def test_reads_contacts(write_csv):
    path = write_csv('name;birthdate;note\nZoë;2000-02-29;likes cake\nŁukasz;1955-12-31;\n')
    assert b.read_birthdays_from_csv(path) == [ZOE, LUKASZ]


def test_reads_csv_saved_by_excel(write_csv):
    path = write_csv('name;birthdate;note\nZoë;2000-02-29;likes cake\n', encoding='utf-8-sig')
    assert b.read_birthdays_from_csv(path) == [ZOE]


def test_note_column_is_optional(write_csv):
    path = write_csv('name;birthdate\nŁukasz;1955-12-31\n')
    assert b.read_birthdays_from_csv(path) == [LUKASZ]


@pytest.mark.parametrize('bad_row, reason', [
    ('Sam;31/12/1990;', 'bad date'),
    ('Sam;;', 'bad date'),
    ('Sam', 'bad date'),
    (';1990-01-01;', 'no name'),
    ('Łukasz;1955-12-31;', 'duplicate'),
])
def test_skips_and_reports_bad_rows(write_csv, capsys, bad_row, reason):
    path = write_csv(f'name;birthdate;note\nŁukasz;1955-12-31;\n{bad_row}\n')
    assert b.read_birthdays_from_csv(path) == [LUKASZ]
    message = capsys.readouterr().err
    assert 'line 3' in message
    assert reason in message


def test_same_name_with_different_birthdate_is_kept(write_csv):
    path = write_csv('name;birthdate\nSam;1990-01-01\nSam;1991-01-01\n')
    assert len(b.read_birthdays_from_csv(path)) == 2


def test_missing_column_is_an_error(write_csv):
    path = write_csv('name,birthdate\nSam,1990-01-01\n')
    with pytest.raises(ValueError, match='no column named'):
        b.read_birthdays_from_csv(path)


# --- Creating events ---

@pytest.mark.parametrize('year, expected', [
    (2027, datetime.date(2027, 3, 1)),
    (2028, datetime.date(2028, 2, 29)),
])
def test_leap_day_birthday(year, expected):
    assert b.birthday_in_year(ZOE['birthdate'], year) == expected


def test_event_details():
    [event] = b.create_birthday_events([ZOE], 2028)
    assert event.name == "Zoë's birthday"
    assert event.begin.date() == datetime.date(2028, 2, 29)
    assert event.all_day
    assert event.description == 'likes cake'


def test_leaves_out_people_not_yet_born():
    assert b.create_birthday_events([ZOE], 1999) == []
    assert len(b.create_birthday_events([ZOE], 2000)) == 1


def test_uid_never_changes():
    # If this fails, re-importing will duplicate birthdays already in people's calendars
    assert (b.birthday_uid('Zoë', datetime.date(2000, 2, 29), 2027)
            == '0d6870b7-d8f4-560b-9d9c-43296454d124@birthdays')


def test_uids_differ_by_person_and_year():
    uids = {
        b.birthday_uid(person['name'], person['birthdate'], year)
        for person in (ZOE, LUKASZ) for year in (2027, 2028)
    }
    assert len(uids) == 4


# --- Reminders ---

@pytest.mark.parametrize('value, days', [('0d', 0), ('1d', 1), ('10d', 10), ('1w', 7), ('2W', 14)])
def test_reminder_argument(value, days):
    assert b.parse_args(['--remind', value]).remind == [days]


@pytest.mark.parametrize('value', ['1', 'd', '1h', '-1d', '1.5d', 'soon'])
def test_rejects_bad_reminder(value):
    with pytest.raises(SystemExit):
        b.parse_args([f'--remind={value}'])


def test_no_reminders_by_default():
    assert b.parse_args([]).remind == []
    [event] = b.create_birthday_events([ZOE], 2027)
    assert 'VALARM' not in event.serialize()


@pytest.mark.parametrize('days, trigger, text', [
    (0, 'PT9H', 'today'),
    (1, '-PT15H', 'tomorrow'),
    (7, '-P6DT15H', 'in 7 days'),
])
def test_reminder_goes_off_at_nine(days, trigger, text):
    [event] = b.create_birthday_events([ZOE], 2027, [days])
    lines = event.serialize().splitlines()
    assert f'TRIGGER:{trigger}' in lines
    assert 'ACTION:DISPLAY' in lines
    assert f"DESCRIPTION:Zoë's birthday is {text}" in lines


def test_repeated_reminders_are_added_once():
    [event] = b.create_birthday_events([ZOE], 2027, [0, 7, 7])
    assert len(event.alarms) == 2


def test_reminders_do_not_change_uid():
    [plain] = b.create_birthday_events([ZOE], 2027)
    [reminded] = b.create_birthday_events([ZOE], 2027, [1])
    assert plain.uid == reminded.uid


# --- Writing the file ---

def test_file_format(tmp_path):
    path = tmp_path / 'out.ics'
    b.create_ical_file(b.create_birthday_events([ZOE, LUKASZ], 2027), path)

    raw = path.read_bytes()
    assert raw.count(b'DTSTAMP') == 2
    assert raw.count(b'\n') == raw.count(b'\r\n')
    assert b'\r\r\n' not in raw

    names = {event.name for event in Calendar(raw.decode('utf-8')).events}
    assert names == {"Zoë's birthday", "Łukasz's birthday"}


# --- Command line ---

def test_argument_defaults(monkeypatch):
    monkeypatch.setattr(b, 'default_year', lambda: 2027)
    args = b.parse_args([])
    assert (args.year, args.input, args.output) == (2027, 'birthdays.csv', 'birthdays_2027.ics')


def test_default_output_uses_chosen_year():
    assert b.parse_args(['--year', '2030']).output == 'birthdays_2030.ics'


@pytest.mark.parametrize('year', ['soon', '27', '-5'])
def test_rejects_bad_year(year):
    with pytest.raises(SystemExit):
        b.parse_args([f'--year={year}'])


def test_main_writes_chosen_output(write_csv, tmp_path, capsys):
    source = write_csv('name;birthdate\nŁukasz;1955-12-31\n')
    output = tmp_path / 'custom.ics'
    assert b.main(['-y', '2027', '-i', str(source), '-o', str(output)]) == 0
    assert 'DTSTART;VALUE=DATE:20271231' in output.read_text(encoding='utf-8')
    assert 'Wrote 1 birthdays' in capsys.readouterr().out


def test_main_adds_reminders_without_warnings(write_csv, tmp_path, recwarn):
    source = write_csv('name;birthdate\nŁukasz;1955-12-31\n')
    output = tmp_path / 'out.ics'
    assert b.main(['-y', '2027', '-i', str(source), '-o', str(output), '-r', '1w', '-r', '0d']) == 0
    assert output.read_text(encoding='utf-8').count('BEGIN:VALARM') == 2
    assert not recwarn.list


def test_main_reports_missing_input(tmp_path, capsys):
    output = tmp_path / 'out.ics'
    assert b.main(['-i', str(tmp_path / 'nope.csv'), '-o', str(output)]) == 1
    assert 'Error' in capsys.readouterr().err
    assert not output.exists()
