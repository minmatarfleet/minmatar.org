"""Numbers and ids the capital pilot database runs on."""

from datetime import date

# Dreadnought, lancer dreadnought, carrier, FAX, supercarrier, titan: the same
# classes as feed.constants.CAPITAL_SHIP_GROUPS, which names them; zKill is
# asked by group id.
CAPITAL_GROUP_IDS = (485, 4594, 547, 1538, 659, 30)

ACTIVE_DAYS = 180
# Killmails before this can't be read.
HISTORY_START = date(2016, 1, 1)
ACTIVITY_REFRESH_DAYS = 7
AFFILIATION_REFRESH_HOURS = 24
ZKILL_PAGE_SIZE = 200
MAX_PAGES = 50
# Two seconds apart: the affiliation job on the same worker also reads zKill,
# and a ban would stop the killmail feed too.
ZKILL_SLEEP_SECONDS = 2.2
RUN_BUDGET_SECONDS = 300
# This many refusals in a row means zKill itself is the problem.
MAX_REJECTIONS_IN_A_ROW = 3
RETRY_FAILED_HOURS = 24
# Pilots who left are checked less often, with whatever time is left.
MOVED_ON_REFRESH_DAYS = 30
