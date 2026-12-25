"""Works out when a schedule last came round, from the rules cron and launchd are written in."""
import datetime

FIELDS = (("minute", 0, 59), ("hour", 0, 23), ("day", 1, 31), ("month", 1, 12), ("weekday", 0, 7))
NAMES = {"month": "jan feb mar apr may jun jul aug sep oct nov dec".split(), "weekday": "sun mon tue wed thu fri sat".split()}
SHORT = {"@hourly": "0 * * * *", "@daily": "0 0 * * *", "@midnight": "0 0 * * *", "@weekly": "0 0 * * 0", "@monthly": "0 0 1 * *",
         "@yearly": "0 0 1 1 *", "@annually": "0 0 1 1 *"}
# The furthest back a schedule is followed.
DAYS = 400


def values(text, field, least, most):
    """The numbers one field of a cron line stands for, or None when it may be any. Raises ValueError for one that cannot be read."""
    if text.startswith("*") and text in ("*", "*/1"):
        return None
    names, found = NAMES.get(field, ()), set()
    number = lambda word: names.index(word[:3].lower()) + (field == "month") if word[:3].lower() in names else int(word)
    for part in text.split(","):
        span, _, step = part.partition("/")
        first, dash, last = span.partition("-")
        start = least if span == "*" else number(first)
        end = most if span == "*" or step and not dash else number(last) if dash else start
        found.update(range(start, end + 1, int(step or 1)))
    if not found or min(found) < least or max(found) > most:
        raise ValueError(text)
    return {value % 7 for value in found} if field == "weekday" else found


def cron(line):
    """(the rule at the start of a crontab line, the command after it). The rule is None for one that follows no clock."""
    if line.startswith("@"):
        word, _, command = line.partition(" ")
        return (cron(f"{SHORT[word]} x")[0] if word in SHORT else None), command.strip()
    parts = line.split(None, 5)
    if len(parts) < 6:
        raise ValueError(line)
    return {name: values(text, name, least, most) for text, (name, least, most) in zip(parts, FIELDS)}, parts[5]


def launchd(rows):
    """The rules in a job's StartCalendarInterval. A field it leaves out may be any."""
    named = {"minute": "Minute", "hour": "Hour", "day": "Day", "month": "Month", "weekday": "Weekday"}
    return [{name: {row[key] % 7 if name == "weekday" else row[key]} if key in row else None for name, key in named.items()}
            for row in (rows if isinstance(rows, list) else [rows])]


def on_day(rule, day):
    if rule["month"] and day.month not in rule["month"]:
        return False
    date, week = rule["day"], rule["weekday"]
    by_date, by_week = not date or day.day in date, not week or day.isoweekday() % 7 in week
    # With a day of the month and one of the week, either will do.
    return by_date or by_week if date and week else by_date and by_week


def last_due(rules, now):
    """When any of these rules last came round, in seconds since 1970, or None when none did."""
    moment = datetime.datetime.fromtimestamp(now)
    for back in range(DAYS):
        day = moment.date() - datetime.timedelta(days=back)
        limit = (moment.hour, moment.minute) if not back else (23, 59)
        times = [(hour, minute) for rule in rules if on_day(rule, day) for hour in rule["hour"] or range(24) for minute in rule["minute"] or range(60)
                 if (hour, minute) <= limit]
        if times:
            return datetime.datetime.combine(day, datetime.time(*max(times))).timestamp()
    return None
