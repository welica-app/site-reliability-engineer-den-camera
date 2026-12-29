"""The den camera, as a simulation. You do not need to read this file.

It plays a morning second by second and counts people. No real page is ever loaded.
The commands stand in README.md.
"""
import base64
import importlib.util
import json
import math
import re
import sys
import zipfile
import zlib
from collections import deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
SETTINGS = HERE / "settings.json"
KEPT = HERE / "versions"
RUNS = KEPT / "runs.json"
SEALED = (
    "eJxtkEFvwjAMhf+KlTOqAqsA9brTztsNOKRpWqKmdpSkqhDiv88JG5oYlarmuc+fn3MVnbqIBq4C1WT4IL7OBiYKaHGAyOeFRgOz"
    "FysQMamQ2PO2l6y8Ie9yy3oj+cn/Hflc2BU1WZyTiazrPcsUaG5d0YfDpmZHfmUlTyvImsX2p8AV4WjITiG3zUY2UgK8q+AoNnAU"
    "nxzLRg5VHQXkvGiW6JU3AfycIiQuaV4nKCAEy5U+ECbwajBVXiRD6wLN3ZpmTNwbE/lYwQf7J6XPFg2UjSOoQVmE9pJZxvV/GPUT"
    "g2O1So93x45HvJ5yJ66gp1DSRk4LwahI+Ghd/2t9hu8fjtaoAItyYwSaE1BfqJ1BUNiBxUT3MUhLBfn6HBF7F+NcJU435umz0WO5"
    "8Z4XzxN+v+Q68FanObyS+U6howWz0AqREiTGvpAFeLp9AyA/vm4="
)

FIRST = {
    "camera": {"picture": "wide"},
    "page": {
        "machines": 2,
        "picture_waits_for_count": True,
        "count_every_seconds": 60,
        "ask_again_after_seconds": 0,
        "wait_doubles": False,
    },
    "counter": {"machines": 1, "tidy_up_at": "07:04"},
}
PRICE, LIMIT, SEEN, COUNT = 9, 60, 95, 75
PLACES, ANSWERS, MOST = 1500, 900, 1300
GIVE_UP, LONGEST, FRESH = 2, 180, 180
LAST_YEAR = dict(name="Last year's morning", start=420, people=40000, slope=900, minutes=48, troubles=[])


def stop(text):
    print(text)
    sys.exit(1)


def clock(minute):
    return f"{minute // 60:02}:{minute % 60:02}"


def minute_of(text):
    m = re.fullmatch(r"(\d{1,2}):(\d\d)", str(text).strip())
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        return None
    return int(m[1]) * 60 + int(m[2])


# ---------- the simulation

def simulate(settings, day):
    """Play one morning. Gives back the two results and one row for each minute."""
    page, counter = settings["page"], settings["counter"]
    waits, every = page["picture_waits_for_count"], page["count_every_seconds"]
    again, doubles = page["ask_again_after_seconds"], page["wait_doubles"]
    places = PLACES * page["machines"]
    speed = min(ANSWERS * counter["machines"], MOST)
    seconds = day["minutes"] * 60
    troubles = [tuple(x) for x in day["troubles"]]
    tidy = (minute_of(counter["tidy_up_at"]) - day["start"]) * 60
    if 0 <= tidy < seconds and not day.get("no_tidy_up"):
        troubles.append((tidy, 20, 0.0))
    asks = [{} for _ in range(seconds + 1000)]
    gets_old = [0.0] * (seconds + 1000)
    queue, open_questions = deque(), {}
    total = 1 - math.exp(-seconds / day["slope"])
    in_place = came = loaded = seeing = counted = 0.0
    wanted_all = seen_all = counted_all = 0.0
    rows, waits_now, taken_now = [], [], []

    def put(t, key, n):
        if n > 1e-9 and t < len(asks):
            asks[t][key] = asks[t].get(key, 0) + n

    def failed(t, key, n, opened):
        """A question got no answer, or found no free place, at second t. opened: the page itself is there."""
        nonlocal seeing, counted
        has_page, tries = key
        if has_page and tries == 0:
            if waits:
                seeing -= n
            if every <= FRESH:
                counted -= n
        tries = min(tries + 1, 12)
        if not opened:                      # the page did not open: three tries, then the person leaves
            if tries < 3:
                put(t + 10, (False, tries), n)
            return
        wait = min(again * (2 ** (tries - 1) if doubles else 1), LONGEST)
        if wait >= 2:                         # not all in the same second: from half of the wait to one and a half
            for j in range(wait):
                put(t + wait - wait // 2 + j, (True, tries), n / wait)
        else:
            put(t + 1, (True, tries), n)

    row = dict.fromkeys(("new", "want", "see", "count", "first", "repeated", "in_time", "too_late", "places", "loaded"), 0.0)
    for t in range(seconds):
        people = day["people"] * (math.exp(-t / day["slope"]) - math.exp(-(t + 1) / day["slope"])) / total
        if "nobody_new_after" in day and t >= day["nobody_new_after"]:
            people = 0
        came += people
        row["new"] += people
        put(t, (False, 0), people)
        counted -= gets_old[t]
        for box, key in open_questions.pop(t, []):
            if box[0] > 1e-9:
                n, box[0] = box[0], 0.0
                box[1] += n
                in_place -= n
                failed(t, key, n, True)
        now, asks[t] = asks[t], {}
        want_place, free = sum(now.values()), max(0.0, places - in_place)
        share = min(1.0, free / want_place) if want_place else 1.0
        taken_now.append(share)
        for key, n in now.items():
            row["first" if key[1] == 0 else "repeated"] += n
            got = n * share
            if n - got > 1e-9:
                failed(t, key, n - got, key[0])
            if not key[0]:
                loaded += got
                if not waits:
                    seeing += got
            box = [got, 0.0]                  # still waited for, given up
            queue.append((box, key))
            in_place += got
            open_questions.setdefault(t + GIVE_UP, []).append((box, key))
        power = speed
        for begin, long, part in troubles:
            if begin <= t < begin + long:
                power *= part
        while queue and power > 1e-9:
            box, key = queue[0]
            size = box[0] + box[1]
            if size <= 1e-9:
                queue.popleft()
                continue
            part = min(1.0, power / size)
            alive, dead = box[0] * part, box[1] * part
            box[0] -= alive
            box[1] -= dead
            power -= alive + dead
            in_place -= alive
            row["in_time"] += alive
            row["too_late"] += dead
            if alive > 0:
                old_page = key[0] and key[1] == 0
                if waits and not old_page:
                    seeing += alive
                if every > FRESH or not old_page:
                    counted += alive
                if every > FRESH:
                    gets_old[min(t + FRESH, seconds)] += alive
                put(t + every, (True, 0), alive)
        waits_now.append(sum(b[0] + b[1] for b, _ in queue) / speed)
        wanted_all += came
        seen_all += seeing
        counted_all += counted
        row["places"] += max(in_place, min(want_place, places) * 0.1) / places / 60
        for name, value in (("want", came), ("see", seeing), ("count", counted), ("loaded", loaded)):
            row[name] += value / 60
        if t % 60 == 59:
            rows.append(row)
            row = dict.fromkeys(row, 0.0)
    return dict(seen=100 * seen_all / wanted_all, count=100 * counted_all / wanted_all, rows=rows,
                waits=waits_now, share=taken_now)


# ---------- settings and versions

def read_settings():
    if not SETTINGS.exists():
        stop("There is no settings.json yet. It comes with part 3: python3 den.py open 3")
    try:
        new = json.loads(SETTINGS.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        stop(f"settings.json cannot be read. Look at line {error.lineno}: {error.msg}.\n"
             "Often a comma or a quote is missing. The words true and false have small letters.")
    faults = []
    for part, values in FIRST.items():
        if not isinstance(new, dict) or not isinstance(new.get(part), dict):
            stop(f'settings.json has no part "{part}".')
        for name in values:
            if name not in new[part]:
                faults.append(f"{part}: {name} is missing")
        for name in new[part]:
            if name not in values:
                faults.append(f"{part}: {name} is not a setting. Is it spelled right?")
    if faults:
        stop("settings.json needs a repair:\n  " + "\n  ".join(faults))

    def whole(part, name, low, high):
        v = new[part][name]
        if type(v) is not int or not low <= v <= high:
            faults.append(f"{name} must be a whole number from {low} to {high}")

    whole("page", "machines", 1, 40)
    whole("counter", "machines", 1, 40)
    whole("page", "count_every_seconds", 10, 900)
    whole("page", "ask_again_after_seconds", 0, LONGEST)
    for name in ("picture_waits_for_count", "wait_doubles"):
        if type(new["page"][name]) is not bool:
            faults.append(f"{name} must be true or false, without quotes")
    if new["camera"]["picture"] not in ("wide", "tall"):
        faults.append('picture must be "wide" or "tall"')
    if minute_of(new["counter"]["tidy_up_at"]) is None:
        faults.append('tidy_up_at must be a time such as "07:04"')
    if faults:
        stop("settings.json needs a repair:\n  " + "\n  ".join(faults))
    return new


def write(path, thing):
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(thing, indent=2) + "\n", encoding="utf-8")


def version_path(n):
    return KEPT / f"settings_{n}.json"


def newest():
    if not version_path(0).exists():
        write(version_path(0), FIRST)
    return max(int(p.stem.split("_")[1]) for p in KEPT.glob("settings_*.json"))


def version(n):
    newest()
    if not version_path(n).exists():
        stop(f"There is no version {n}. Type python3 den.py history to see them.")
    return json.loads(version_path(n).read_text(encoding="utf-8"))


def show(value):
    return json.dumps(value)


def print_plan(old, new):
    """Prints what would change, in the form that Terraform uses. Gives back the number of changes."""
    added = changed = 0
    for part, values in FIRST.items():
        names = [n for n in values if old[part][n] != new[part][n]]
        if not names:
            continue
        replace = part == "camera"
        changed += not replace
        added += replace
        print(f"\n  # den_{part}.main " + ("must be replaced" if replace else "will be updated in-place"))
        print(("-/+" if replace else "  ~") + f' resource "den_{part}" "main" {{')
        for n in names:
            print(f"      ~ {n} = {show(old[part][n])} -> {show(new[part][n])}" + ("  # forces replacement" if replace else ""))
        print("    }")
    if added + changed:
        print(f"\nPlan: {added} to add, {changed} to change, {added} to destroy.")
        print(f"Machines: {machines(new)}, ${cost(new)} a day. Today: {machines(old)}, ${cost(old)} a day.")
    else:
        print(f"No changes. settings.json is the same as version {newest()}.")
    return added + changed


def machines(s):
    return s["page"]["machines"] + s["counter"]["machines"]


def cost(s):
    return PRICE * machines(s)


def do_plan():
    print_plan(version(newest()), read_settings())


def do_apply():
    new = read_settings()
    if not print_plan(version(newest()), new):
        return
    if ask("\nDo you want to do this? Only yes counts as yes: ").lower() != "yes":
        print("Nothing has changed.")
        return
    n = newest() + 1
    write(version_path(n), new)
    print(f"Done. This is version {n} now.")
    if new["camera"]["picture"] == "tall":
        print("The old camera is taken down. The new one lies in a box outside the den, because nobody may go in.\n"
              f"In this simulation you can go back: python3 den.py back {n - 1}. In a real den you could not.")


def do_back(number=""):
    if not number.isdigit():
        stop("Type python3 den.py back 0, with the number of the version that you want back.")
    old, n = version(int(number)), newest() + 1
    write(version_path(n), old)
    write(SETTINGS, old)
    print(f"The settings of version {number} are back, and settings.json shows them. They are version {n} now.")


# ---------- playing a morning

def ask(text):
    try:
        return input(text).strip()
    except EOFError:
        print()
        return ""


def ask_guess():
    text = ask("Your guess: how much of the time will people see her, in percent? ")
    for again in (True, False):
        m = re.search(r"-?\d+(?:[.,]\d+)?", text)
        guess = float(m[0].replace(",", ".")) if m else -1
        if 0 <= guess <= 100:
            return guess
        if again:
            text = ask("Type a number from 0 to 100. ")
    print("This run is kept without a guess.")
    return None


def runs():
    return json.loads(RUNS.read_text(encoding="utf-8")) if RUNS.exists() else []


def percent(x):
    return f"{min(100, max(0, x)):.1f}%"


def played(settings, day):
    if settings["camera"]["picture"] == "tall":
        r = simulate(FIRST, dict(day, people=1))
        full = simulate(FIRST, dict(day, troubles=[], no_tidy_up=True))
        return dict(r, seen=0.0, count=0.0, rows=[dict(x, see=0.0, count=0.0) for x in full["rows"]])
    return simulate(settings, day)


def chart(r, day):
    print("\nEach row is one minute. # stands for people who see her, . for people who want to and do not.\n")
    print("minute   want to watch   see her                          fresh count")
    for i, x in enumerate(r["rows"]):
        if i % 4 and i >= 12:
            continue
        see, count = x["see"] / x["want"], x["count"] / x["want"]
        full = min(30, max(0, round(30 * see)))
        print(f"{clock(day['start'] + i)}    {x['want']:9,.0f}       {'#' * full + '.' * (30 - full)}   {100 * min(1, max(0, count)):4.0f}%")
    if len(r["rows"]) > 12:
        print("From the 13th minute on, every fourth minute is shown.")


def results(r, settings):
    print(f"\nSeen:     {percent(r['seen']):>6}   of all minutes that people wanted to watch, they saw her. Target: {SEEN}%")
    print(f"Count:    {percent(r['count']):>6}   of all those minutes had a fresh count. Target: {COUNT}%")
    print(f"Machines: {'$' + str(cost(settings)):>6}   a day, for {machines(settings)} machines. Limit: ${LIMIT}")


def play(settings, day, number, note=""):
    guess = ask_guess()
    r = played(settings, day)
    print(f"\n{day['name']}, with version {number}" + (f", {note}" if note else ""))
    chart(r, day)
    results(r, settings)
    if guess is not None:
        print(f"Your guess for the first number was {guess:g}%.")
    done = runs()
    done.append(dict(what=day["name"] + (f", {note}" if note else ""), version=number, guess=guess,
                     seen=round(r["seen"], 1), count=round(r["count"], 1), cost=cost(settings)))
    write(RUNS, done)
    return r


def warn_open_change():
    if SETTINGS.exists() and read_settings() != version(newest()):
        print(f"settings.json holds a change that is not applied yet. This run uses version {newest()}.")


def do_replay(name="last-year"):
    warn_open_change()
    if name == "morning":
        if not (KEPT / "morning.json").exists():
            stop("The morning has not come yet.")
        day = sealed()["day"]
    elif name == "last-year":
        day = LAST_YEAR
    else:
        stop("Type python3 den.py replay")
    play(version(newest()), day, newest())


def do_practice(kind="", at="", seconds="", number=""):
    form = "Type it like this: python3 den.py practice stop 07:20 60"
    begin = minute_of(at)
    if kind not in ("stop", "slow") or begin is None or not seconds.isdigit():
        stop(form + "\nThe kind is stop or slow. Then come the minute and the length in seconds.")
    if not 420 <= begin <= 467 or not 30 <= int(seconds) <= 300:
        stop("The practice day runs from 07:00 to 07:48. The trouble lasts from 30 to 300 seconds.")
    if number and not number.isdigit():
        stop("The last number is a version, such as 0.")
    warn_open_change()
    n = int(number) if number else newest()
    part = 0.0 if kind == "stop" else 0.5
    day = dict(name="Practice day", start=420, people=120000, slope=700, minutes=48,
               troubles=[((begin - 420) * 60, int(seconds), part)])
    words = "the counter stops" if kind == "stop" else "the counter works at half speed"
    play(version(n), day, n, f"{words} at {at} for {seconds} seconds")


def do_what_if(name=""):
    ideas = {"nobody-new": ("nobody new comes after 07:05", dict(nobody_new_after=300)),
             "no-tidy-up": ("the counter does not stop to tidy up", dict(no_tidy_up=True))}
    if not name:
        print("Last year's morning can be played again with one thing changed. There are two changes:\n")
        for key, (words, _) in ideas.items():
            print(f"  python3 den.py what-if {key:12}{words}")
        return
    if name not in ideas:
        stop("Type python3 den.py what-if nobody-new or python3 den.py what-if no-tidy-up")
    words, change = ideas[name]
    print(f"Last year's morning again, with last year's settings. One thing is different: {words}.")
    r = simulate(FIRST, dict(LAST_YEAR, **change))
    chart(r, LAST_YEAR)
    print(f"\nSeen: {percent(r['seen'])} of all minutes that people wanted to watch.")


def sealed():
    return json.loads(zlib.decompress(base64.b64decode(SEALED)))


def do_morning():
    kept = KEPT / "morning.json"
    if kept.exists():
        print("The morning is over, and it comes only once. This is what happened.\n")
        print(json.loads(kept.read_text(encoding="utf-8"))["text"])
        return
    if not (HERE / "mornings").exists():
        stop("First comes the practice day of part 4: python3 den.py open 4")
    warn_open_change()
    n = newest()
    print(f"This counts, and it can be played only once. It uses version {n}.")
    if ask("Is this the version that you want? Type yes: ").lower() != "yes":
        print("Then the bear sleeps on. Nothing has happened.")
        return
    day, settings = sealed()["day"], version(n)
    r = play(settings, day, n)
    lines = [day["name"], ""] + day["log"]
    tidy = settings["counter"]["tidy_up_at"]
    if day["start"] <= minute_of(tidy) < day["start"] + day["minutes"]:
        t = clock(minute_of(tidy))
        lines.append(f"{t}:00  The counter stops for 20 seconds to tidy up, as every day.")
    for name, bad, good in (("see", "Fewer than 95 of 100 people see her from this minute on.", "At least 95 of 100 people see her again."),
                            ("count", "Fewer than 95 of 100 people have a fresh count from this minute on.",
                             "At least 95 of 100 people have a fresh count again.")):
        well = True
        for i, x in enumerate(r["rows"]):
            now = x[name] >= 0.95 * x["want"]
            if now != well:
                lines.append(f"{clock(day['start'] + i)}:59  {good if now else bad}")
            well = now
    lines[2:] = sorted(lines[2:], key=lambda s: s[:8])
    big = json.loads(json.dumps(FIRST))
    big["page"]["machines"], big["counter"]["machines"] = 20, 10
    lines += ["", "The same morning, seen and fresh count:"]
    for name, s in ((f"your version {n}", settings), ("last year's settings", FIRST), ("last year's settings, ten times the machines", big)):
        x = r if s is settings else simulate(s, day)
        lines.append(f"  {name:46}{percent(x['seen']):>7}{percent(x['count']):>8}   ${cost(s)} a day")
    text = "\n".join(lines)
    print("\n" + text)
    write(kept, dict(text=text))
    (HERE / "the_morning.txt").write_text(text + "\n", encoding="utf-8")
    print("\nThis list is also in the_morning.txt.\n"
          "To test a next step: change settings.json, apply it, then type python3 den.py replay morning. That run does not count.")


# ---------- the rest

def do_check():
    path = HERE / "check.py"
    if not path.exists():
        stop("check.py comes with part 4: python3 den.py open 4")
    spec = importlib.util.spec_from_file_location("check", path)
    module = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    except Exception as error:
        stop(f"check.py does not start. {type(error).__name__}: {error}")
    right = 0
    for i, wanted in enumerate(sealed()["check"], 1):
        file = HERE / "mornings" / f"morning_{i}.json"
        try:
            word, reason = module.look(file)
            good = str(word).strip().lower() == wanted
            print(f"morning_{i}  {'right    ' if good else 'NOT RIGHT'}  {word}: {reason}")
        except Exception as error:
            good = False
            print(f"morning_{i}  NOT RIGHT  look() stopped. {type(error).__name__}: {error}")
        right += good
    print(f"\n{right} of 8 mornings have the right word. The reasons are not checked. Read them yourself.")


def do_open(number=""):
    file = HERE / f"Part_{number}.zip"
    if number not in ("3", "4") or not file.exists():
        stop("Type python3 den.py open 3 or python3 den.py open 4")
    with zipfile.ZipFile(file) as z:
        for name in z.namelist():
            if (HERE / name).exists():
                print(f"{name} is there already. I leave it as it is.")
            else:
                z.extract(name, HERE)
                print(f"New: {name}")


def do_history():
    newest()
    done = runs()
    for n in range(newest() + 1):
        s = version(n)
        print(f"\nVersion {n}: " + ("last year's settings" if n == 0 else ""))
        if n:
            old = version(n - 1)
            for part in FIRST:
                for name in FIRST[part]:
                    if old[part][name] != s[part][name]:
                        print(f"  {part}: {name} {show(old[part][name])} -> {show(s[part][name])}")
        for x in done:
            if x["version"] == n:
                guess = "" if x["guess"] is None else f", guess {x['guess']:g}%"
                print(f"  {x['what']}: seen {x['seen']}%, count {x['count']}%, ${x['cost']} a day{guess}")


def do_hint(part=""):
    file = HERE / "hints" / f"part_{part}.txt"
    if not part.isdigit() or not file.exists():
        stop("Type python3 den.py hint 1, with the number of the part.")
    hints = [h.strip() for h in file.read_text(encoding="utf-8").split("\n---\n")]
    kept = KEPT / "hints.json"
    seen = json.loads(kept.read_text(encoding="utf-8")) if kept.exists() else {}
    n = min(seen.get(part, 0) + 1, len(hints))
    print("\n\n".join(hints[:n]))
    print(f"\nThis was hint {n} of {len(hints)}.")
    seen[part] = n
    write(kept, seen)


def do_logbook(part=""):
    text = (HERE / "logbook.md").read_text(encoding="utf-8-sig")
    m = re.search(rf"^## Part {re.escape(part)}\b[^\n]*\n(.*?)(?=^## Part |\Z)", text, re.M | re.S)
    if not part or not m:
        stop("Type python3 den.py logbook 1, with the number of the part.")
    body = m[1].strip()
    print(body)
    print(f"\n[{len(body)} characters. The box in the app takes 3,000.]")


def do_ready():
    if sys.version_info < (3, 9):
        stop(f"This is Python {sys.version.split()[0]}. You need 3.9 or newer.")
    missing = [n for n in ("logbook.md", "Part_3.zip", "Part_4.zip", "last_year/log.txt", "hints/part_1.txt") if not (HERE / n).exists()]
    if missing:
        stop("These files are missing: " + ", ".join(missing) + ". Unpack the whole ZIP, and open the folder that holds den.py.")
    KEPT.mkdir(exist_ok=True)
    newest()
    print("The camera is on. The bear is asleep. You are ready.")


COMMANDS = {"ready": do_ready, "what-if": do_what_if, "open": do_open, "plan": do_plan, "apply": do_apply, "back": do_back,
            "replay": do_replay, "practice": do_practice, "check": do_check, "morning": do_morning, "history": do_history,
            "hint": do_hint, "logbook": do_logbook}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        stop("The commands stand in README.md. Start with: python3 den.py ready")
    try:
        COMMANDS[sys.argv[1]](*sys.argv[2:])
    except TypeError as error:
        if "positional argument" not in str(error):
            raise
        stop("There are too many words after the command. README.md shows how each one is typed.")


if __name__ == "__main__":
    main()
