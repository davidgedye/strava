#!/usr/bin/env python3
"""
Correct activities in data/history/ that were re-typed or deleted on Strava after
they were imported, then rebuild the totals. (The daily update only adds new IDs.)

Needs the complete history directory, since the indexes are rebuilt from it.
Prints a before/after summary; changes nothing unless --apply is given.

Usage:
    python3 repair_history.py [--set-types ID=Hike,ID=Squash] [--remove ID,ID]
                              [--history data/history] [--manifest FILE] [--apply]

--manifest writes the affected periods and removed files as JSON, for the workflow.
"""

import argparse
import json
import sys
from pathlib import Path

from incremental_update import (
    RUN_TYPES, rebuild_month_index, rebuild_year_index, rebuild_summary,
)


def split_list(raw):
    return [s.strip() for s in raw.split(',') if s.strip()]


def lifetime(history_dir):
    years = json.loads((history_dir / 'summary.json').read_text())['years']
    return sum(y['run_count'] for y in years), sum(y['run_distance_mi'] for y in years)


def main():
    ap = argparse.ArgumentParser(description='Correct re-typed or deleted activities')
    ap.add_argument('--set-types', default='', help='Comma-separated ID=Type pairs')
    ap.add_argument('--remove',    default='', help='Comma-separated IDs to remove')
    ap.add_argument('--history',   default='data/history')
    ap.add_argument('--manifest',  default=None)
    ap.add_argument('--apply',     action='store_true')
    args = ap.parse_args()

    history_dir = Path(args.history)
    index_file  = history_dir / 'activity-index.json'
    index       = json.loads(index_file.read_text())

    new_types = {}
    for pair in split_list(args.set_types):
        act_id, sep, new_type = pair.partition('=')
        if not sep or not new_type.strip():
            sys.exit(f'ERROR: expected ID=Type, got {pair!r}')
        new_types[act_id.strip()] = new_type.strip()
    removals = split_list(args.remove)

    if not new_types and not removals:
        sys.exit('ERROR: nothing to do; give --set-types and/or --remove')
    if set(new_types) & set(removals):
        sys.exit('ERROR: the same ID is in both --set-types and --remove')

    # Find and check everything before changing anything
    changes = []
    for act_id in [*new_types, *removals]:
        if act_id not in index:
            sys.exit(f'ERROR: activity {act_id} is not in the history')
        where = index[act_id]
        path  = history_dir / str(where['year']) / f"{where['month']:02d}" / f'{act_id}.json'
        if not path.exists():
            sys.exit(f'ERROR: missing file {path}')
        changes.append((act_id, where, path, json.loads(path.read_text())))

    months, periods = set(), set()
    for act_id, where, path, act in changes:
        new_type = new_types.get(act_id)
        print(f"  {act['date'][:10]}  {act['distance_mi']:6.2f} mi  {act['type']} -> "
              f"{new_type or 'REMOVED'}  {act['name']}")
        months.add((where['year'], where['month']))
        # Route pages only show runs
        if act['type'] in RUN_TYPES or new_type in RUN_TYPES:
            periods |= {str(where['year']), f"{where['year']}-{where['month']:02d}"}

    was_runs = {act_id for act_id, _, _, act in changes if act['type'] in RUN_TYPES}
    count, miles = lifetime(history_dir)
    print(f'Before: {count:,} runs, {miles:,.2f} mi')
    print(f"Route pages affected: {', '.join(sorted(periods)) or 'none'}")

    if not args.apply:
        print('Dry run: nothing changed.')
        return

    for act_id, where, path, act in changes:
        if act_id in new_types:
            act['type'] = new_types[act_id]
            path.write_text(json.dumps(act, separators=(',', ':')))
        else:
            path.unlink()
            del index[act_id]

    for year, month in sorted(months):
        rebuild_month_index(year, month, history_dir)
    for year in sorted({y for y, _ in months}):
        rebuild_year_index(year, history_dir)
    rebuild_summary(history_dir)
    index_file.write_text(json.dumps(index, separators=(',', ':')))

    # The totals must move by exactly these changes. Anything else means the local
    # history was incomplete or stale, and must not be uploaded.
    for act_id, where, path, act in changes:
        was_run, is_run = act_id in was_runs, new_types.get(act_id) in RUN_TYPES
        count += is_run - was_run
        miles += (is_run - was_run) * act['distance_mi']
    new_count, new_miles = lifetime(history_dir)
    print(f'After:  {new_count:,} runs, {new_miles:,.2f} mi')
    if new_count != count or abs(new_miles - miles) > 0.05:
        sys.exit(f'ERROR: expected {count:,} runs, {miles:,.2f} mi. '
                 'Is the history directory complete? Do not upload it.')

    if args.manifest:
        removed = [str(p.relative_to(history_dir)) for i, _, p, _ in changes if i in removals]
        Path(args.manifest).write_text(json.dumps(
            {'periods': sorted(periods), 'removed_files': removed}))


if __name__ == '__main__':
    main()
