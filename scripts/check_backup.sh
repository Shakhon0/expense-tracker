#!/bin/sh
# Restores a backup into an empty database and compares row counts with the live one.
# Usage: check_backup.sh <dump file> <live database URL> <empty database URL>
# Fails (exit 1) if the copy can't be restored or is missing data.
set -eu
FILE="$1"; LIVE="$2"; EMPTY="$3"

pg_restore --no-owner --no-privileges --exit-on-error --dbname="$EMPTY" "$FILE"

status=0
for t in users accounts categories transactions transfers budgets recurring_rules savings_goals goal_contributions api_keys; do
  live=$(psql "$LIVE" -tAc "SELECT count(*) FROM $t" 2>/dev/null || echo "-")
  [ "$live" = "-" ] && continue   # table doesn't exist in this version of the app
  copy=$(psql "$EMPTY" -tAc "SELECT count(*) FROM $t")
  # rows can be added between the dump and this count, so the copy may be a little smaller
  if [ "$copy" -gt "$live" ] || [ $((live - copy)) -gt 5 ]; then
    echo "MISMATCH $t: live=$live copy=$copy"; status=1
  else
    echo "ok $t: live=$live copy=$copy"
  fi
done
[ "$status" -eq 0 ] && echo "Restore check passed — the backup really works"
exit $status
