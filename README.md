# The den camera

## Set up

1. Unpack the ZIP into a folder of its own. In Visual Studio Code, choose File, Open Folder, and take the folder that holds `den.py`. Then choose Terminal, New Terminal.
2. Type `python3 --version`. You need 3.9 or newer. If Python is missing, get it from python.org. On Windows, always type `py -3` in place of `python3`.
3. Type `python3 den.py ready`. It must end with "You are ready."

Nothing here goes to the internet, and no real page is loaded. The simulation counts groups of people second by second. It leaves out slow telephones, people who press reload, and people who close the page early.

## The commands

Each one starts with `python3 den.py`.

| Command | What it does |
|---|---|
| `what-if` | Part 2: plays last year with one thing changed. Type it alone to see the two changes |
| `open 3` | unpacks the files of part 3 or 4 |
| `plan` | shows what `settings.json` would change |
| `apply` | shows the plan, and makes it happen if you type yes |
| `replay` | plays last year's morning with your newest version |
| `back 0` | brings the settings of an older version back |
| `history` | shows every version and its results |
| `practice` | Part 4: `Part_4.pdf` shows how |
| `check` | Part 4: tests your `check.py` |
| `morning` | Part 5: the real morning, once |
| `hint 1` | shows the next hint of a part |
| `logbook 1` | shows a part of your logbook, to copy into the app |
