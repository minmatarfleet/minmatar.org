# The corporation quiz

Four questions at `/alliance/corporations/quiz/`, five for experienced pilots, end on one corporation and its Apply button (#3838). Nobody signs in for it.
The screens and why they look that way are in [the design](../design/corporation-quiz/README.md).

| Part | Where |
| --- | --- |
| Matching rule, no database | `backend/recruitment/quiz.py` |
| What it knows about each corporation | `backend/recruitment/quiz_corporations.py` |
| Finished quizzes | `QuizResult`, `backend/recruitment/quiz_results.py` |
| Answers, timezone, wording | `frontend/app/src/helpers/corporations/quiz.ts` |
| Pages | `CorporationQuiz.astro`, `CorporationQuizResult.astro` |
| Bot's reply | `bot/app/apply_reply.py` |

## Who can be the result

Recruiting corporations that list when they play: every one in the alliance, and the associates whose profile says they mine
(Minmatar Extraction Company is one). **A corporation without timezones is never a result**: staff set
them in Django admin (`EveCorporation.timezones`). One that has turned applications off isn't either
([own-application.md](own-application.md#turning-applications-off)).

## The matching rule

Points for each answer that fits; the most points win. A tie goes to the corporation that does more of what they want, then to
the one with more pilots when they play.

| Answer | Points | Fits when |
| --- | --- | --- |
| New to EVE | 5 | It is the Academy, which is this answer's result, unless they want to mine (below) |
| New to PvP | 5 | No *required* rule asks for kills, skill points or ships, and it isn't the Academy |
| Experienced | 5 | It isn't the Academy, and doesn't require 50M skill points or more, unless they have capitals or want to fly them |
| Small gangs, big fleets | 4 | 35% of its kills are in small gangs, 30% in fleets |
| Black ops, capitals, mining | 4 | At least 3 pilots do it, and one in four |
| When | 3 | The region is in its timezones |
| Small, big | 2 | Under 40 pilots, or 40 and more |
| Alts and capitals | 1 | It flies capitals, by the rule above |

- **Mining corporations** are the ones whose profile says mining, not "both". They are left out of small gangs, big fleets,
  black ops and capitals. A pilot new to EVE who wants to mine gets one instead of the Academy, which teaches PvP; without one
  that asks for nothing, the Academy.
- Only experienced pilots are asked "Any alts or capitals?". It tells Rattini Tribe, which requires 50M skill points and wants
  capital alts, from Soltech Armada. "A few alts" matches like "Just my main"; it is kept on the result to learn from.
- The result page tells an experienced pilot what the corporation requires.
- Black ops counts pilots on kills in Black Ops hulls in the last 90 days, because that tribe's roster is hidden. The page says
  whether a corporation flies them, never how many pilots do. Capitals
  counts the capital tribe groups' members, and mining the Mining group's.
- "When" is on the pilot's own clock. The region whose evening (18:00 to 23:00) is closest to it is the one matched.
- A requirement written only in a corporation's text, or marked preferred, isn't a rule, so the quiz sends new pilots there
  anyway. The CEO adds a required one in the corporation's settings.
- Fight sizes and pilots come from the cached corporation stats
  ([cached aggregates](../architecture/cached-aggregates.md)). Until they are in, a corporation doesn't fit on them. What the
  quiz knows is itself kept for five minutes, so a changed setting takes that long to show.
- The line for new pilots ("Teaches by playing") is `EveCorporation.new_pilots_line`, which the CEO edits on the settings page.

## Links and what they count

`/go/<code>/quiz` opens the quiz with `?via=<code>`. The code stays in the address through the result, the corporation's page and
the application; no cookie holds it. An application keeps the link in `outreach`.

- **Make a named link:** Corporation applications > Links, "Make a link". Pick where it goes (r/evejobs, r/eve, the EVE
  forums, Discord, one pilot, or somewhere else) and a name. For one pilot the dialog gives a message that says the link shows
  us what they did with it: the privacy page says that we tell them. The design is in
  [quiz-links](../design/quiz-links/README.md).
- **Read it:** the same page lists every named link with who opened it, applied and was accepted. A line opens into the
  address, who made it, and the corporations the quiz matched people with. Bots are left out, and a visitor counts once. The
  scout's replies aren't on it.
- **Who may:** everyone who can open Corporation applications (`applications.manage`), which is the whole alliance. They can
  make links, rename any of them and read the results, links named after one pilot included.
- **The API:** `GET`, `POST` and `PATCH /api/recruitment/links` (`backend/recruitment/named_links.py`). `GET
  /api/recruitment/scout/outreach` lists the scout's replies of the last days asked for, and every named link. Django admin,
  Scout outreach, still has them all, and is where to delete one.

## The bot's reply to "apply"

When someone types only `apply` in #public (any case), the bot replies with a card that opens the quiz. When that message was
itself a reply to someone, the bot answers that person. It answers once in 30 seconds. Its link has the code `apply`.

To go live, a person has to:

1. Turn on **Message Content Intent** for the bot in the Discord Developer Portal (Bot, Privileged Gateway Intents).
2. Restart the bot: `docker compose -f docker-compose-prod.yml restart bot` on the host. A deploy that changes nothing in
   `bot/` may leave it running.
3. Turn off Dyno's own `apply` reply.

The bot asks Discord whether the intent is on before using it, so it starts either way.
