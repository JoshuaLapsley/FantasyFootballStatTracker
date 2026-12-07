"""
WeeklyAutomation.py
===================

The Tuesday-morning update, run by .github/workflows/weekly-update.yml
(or by hand from this folder: python WeeklyAutomation.py).

Steps:
  1. Increase currentWeek in RunProjections.py by 1, then run it.
  2. Fix Sleeper's missing projections for that week: any player whose
     projection_ppr is null gets the projection he had the week before.
  3. Increase completedWeeks in RunWeekly.py by 1, then run it.
  4. Check the images in Data/{year}/Simulations actually changed.
     If not, run RunWeekly.py again (up to MAX_WEEKLY_RUNS times in total),
     and fail if they still haven't changed.

Options:
  --no-bump   don't change the week numbers (re-run the current week)
"""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
RUN_PROJECTIONS = SCRIPT_DIR / "RunProjections.py"
RUN_WEEKLY = SCRIPT_DIR / "RunWeekly.py"
STATS_DIR = SCRIPT_DIR / ".." / "APICallsAndStats"
PROJECTIONS_DIR = STATS_DIR / "Projections" / "SleeperProjections"

LAST_WEEK = 17
MAX_WEEKLY_RUNS = 3


def read_int(path, var):
    match = re.search(rf"^{var}\s*=\s*(\d+)", path.read_text(), re.MULTILINE)
    if not match:
        sys.exit(f"Could not find '{var} = <number>' in {path.name}")
    return int(match.group(1))


def set_int(path, var, value):
    text = path.read_text()
    text, count = re.subn(rf"^({var}\s*=\s*)\d+", rf"\g<1>{value}", text, flags=re.MULTILINE)
    if count != 1:
        sys.exit(f"Expected exactly one '{var} = <number>' in {path.name}, found {count}")
    path.write_text(text)
    print(f"{path.name}: {var} = {value}")


def run_script(path):
    # The scripts use paths relative to CurrentSeason, so run them from here.
    print(f"\n===== Running {path.name} =====", flush=True)
    subprocess.run([sys.executable, path.name], cwd=SCRIPT_DIR, check=True)


def fill_missing_projections(year, week):
    """
    Sleeper sometimes drops a player's projection once he gets hurt.
    For every player in week `week` with a null projection, copy the
    projection he had in week `week - 1`, if he had one.
    """
    folder = PROJECTIONS_DIR / str(year) / "projections"
    this_path = folder / f"week_{week:02d}.json"
    prev_path = folder / f"week_{week - 1:02d}.json"
    if week <= 1 or not prev_path.exists():
        print(f"No week {week - 1} projections to copy from; skipping fix.")
        return

    this_week = json.loads(this_path.read_text())
    previous = {
        (p.get("name"), p.get("position")): p.get("projection_ppr")
        for p in json.loads(prev_path.read_text()).get("players", [])
    }

    fixed, still_missing = [], []
    for p in this_week.get("players", []):
        if p.get("projection_ppr") is not None:
            continue
        old = previous.get((p.get("name"), p.get("position")))
        if old is not None:
            p["projection_ppr"] = old
            fixed.append(f"{p.get('name')} ({p.get('position')}): {old}")
        else:
            still_missing.append(f"{p.get('name')} ({p.get('position')})")

    print(f"\n===== Week {week} projection fix =====")
    print(f"Copied week {week - 1} projection for {len(fixed)} player(s):")
    for line in fixed:
        print(f"  {line}")
    if still_missing:
        print(f"No projection in week {week - 1} either, left null ({len(still_missing)}):")
        for line in still_missing:
            print(f"  {line}")

    if fixed:
        this_path.write_text(json.dumps(this_week, indent=2))


def image_hashes(year):
    folder = STATS_DIR / "Data" / str(year) / "Simulations"
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.glob("*.png"))}


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--no-bump", action="store_true",
                        help="don't increase the week numbers")
    args = parser.parse_args()

    year = read_int(RUN_PROJECTIONS, "year")
    proj_week = read_int(RUN_PROJECTIONS, "currentWeek")
    done_week = read_int(RUN_WEEKLY, "completedWeeks")
    if not args.no_bump:
        proj_week, done_week = proj_week + 1, done_week + 1
        if proj_week > LAST_WEEK or done_week > LAST_WEEK:
            # Not an error: the Tuesday schedule keeps firing all offseason.
            print(f"Week would go past {LAST_WEEK}; the season is over, nothing to do.")
            return

    # 1. Projections
    if not args.no_bump:
        set_int(RUN_PROJECTIONS, "currentWeek", proj_week)
    run_script(RUN_PROJECTIONS)

    # 2. Fix projections Sleeper dropped
    fill_missing_projections(year, proj_week)

    # 3. Weekly stats, 4. make sure the simulation images changed
    if not args.no_bump:
        set_int(RUN_WEEKLY, "completedWeeks", done_week)
    before = image_hashes(year)
    for attempt in range(1, MAX_WEEKLY_RUNS + 1):
        run_script(RUN_WEEKLY)
        after = image_hashes(year)
        unchanged = [name for name, h in after.items() if before.get(name) == h]
        if after and not unchanged:
            print(f"\nAll {len(after)} simulation images changed.")
            break
        print(f"\nSimulation images not updated (attempt {attempt}/{MAX_WEEKLY_RUNS}): "
              f"{unchanged or 'no images found'}")
    else:
        sys.exit("Simulation images still haven't changed; stopping without publishing.")

    print("\nWeekly update finished.")


if __name__ == "__main__":
    main()
