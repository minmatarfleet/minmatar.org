"""The rules an assistant's change can break, and how each says no (#3850)."""

PREVIEW_FIRST = "preview first"
CURRENT_VALUE = "know the current value"
REASON = "give a reason"
EVIDENCE = "bring evidence"
CHECKLIST = "answer the checklist"
ONE_TARGET = "one clear target"
CLEAN_TEXT = "clean text"
A_DAY = "changes right away"
APPROVAL = "needs approval"
NO_CHANGE = "nothing to change"
SITE = "the site said no"
FITTING_VALUE = "a value that fits"
PRICE_STEP = "price step"
PRICE_DRIFT = "price drift"
REQUEST_SIZE = "changes in one request"
REQUESTS_WAITING = "requests waiting"
TRUST = "trust is earned"


class RuleRefused(Exception):
    """A rule said no: which one, what is so now, and what would pass."""

    def __init__(self, rule: str, what: str, following: str):
        super().__init__(f"Refused: {rule}.\n{what}\nNext: {following}")
        self.rule = rule
        self.what = what
        self.following = following
