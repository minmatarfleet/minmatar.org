"""Size limits for text that callers paste or type into the API.

A request schema bounds every free-text field with one of these, so a single
request cannot make the server parse or store an unbounded string.
"""

# An EVE inventory / multibuy / d-scan / moon scan paste.
MAX_PASTE_CHARS = 200_000
# One line of such a paste. Longer lines are not item rows and are skipped.
MAX_PASTE_LINE_CHARS = 300
# One line of an EFT fitting or a similar short list entry.
MAX_FITTING_CHARS = 20_000
# A note, description or message typed by a person.
MAX_NOTE_CHARS = 4_000
# A long-form description edited on the site, such as a doctrine's or a
# fitting's guide text (stored in a TextField; older ones run past a note).
MAX_DESCRIPTION_CHARS = 50_000
