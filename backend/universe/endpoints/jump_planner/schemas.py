"""What the jump planner's endpoints answer with. Light years are rounded
to a tenth; red timers are in seconds, fatigue in minutes."""

from datetime import datetime
from typing import List, Literal, Optional

from ninja import Schema

DockStatus = Literal["docks", "kicks_out", "held", "nowhere"]


class JumpSystem(Schema):
    system_id: int
    system_name: str


class JumpShip(Schema):
    type_id: int
    type_name: str


class JumpOwnedShip(JumpShip):
    character_id: int
    character_name: str
    # Null when we can't tell where the ship is: the pilot says it.
    system: Optional[JumpSystem] = None
    # Docked in an Amarr-held system that isn't frontline.
    can_undock: bool = True


class JumpShipsResponse(Schema):
    owned: List[JumpOwnedShip]
    # Every ship with a jump drive the planner knows, to try one on.
    others: List[JumpShip]


class JumpFatigue(Schema):
    minutes: int
    # Who said so: ESI, the pilot, or nobody (then minutes is 0).
    source: Literal["eve", "typed", "unknown"]


class JumpMapSystem(Schema):
    """x to the right and y down, in light years, as EVE's map shows it."""

    x: float
    y: float
    held_by: Optional[Literal["amarr", "minmatar"]] = None


class JumpPoint(JumpSystem):
    x: float
    y: float
    held_by: Optional[Literal["amarr", "minmatar"]] = None
    # Amarr-held and not frontline.
    closed: bool = False


class JumpTiming(Schema):
    arrive: datetime
    red_seconds: int
    jump: Optional[datetime] = None
    rests: bool = False


class JumpPlan(Schema):
    key: Literal[
        "straight", "rest_one", "rest_all", "leave_later", "rest_first"
    ]
    # The stop rested at, for "rest_one".
    rest_system_name: str = ""
    leaves: datetime
    takes_minutes: int
    last_red_seconds: int
    fatigue_minutes: int
    # One for each stop, in the order of ``stops``.
    timings: List[JumpTiming]


class JumpStation(Schema):
    name: str
    place: str
    lets_in: bool
    is_structure: bool


class JumpKiller(Schema):
    entity_id: int
    kind: Literal["alliance", "corporation"]
    name: str
    capitals: int
    force_recons: int
    black_ops: int


class JumpAsked(Schema):
    """What came of asking for a cyno at a stop."""

    # How many pilots were asked, and how many haven't answered.
    asked: int
    unanswered: int
    # Who said yes.
    character_id: Optional[int] = None
    character_name: str = ""


class JumpOtherSystem(JumpPoint):
    ly_in: float
    ly_on: float
    red_seconds: int
    dock: DockStatus
    dock_name: str
    capitals_lost: int
    # People who could be asked for a cyno there, never who.
    cyno_pilots: int = 0


class JumpStop(JumpPoint):
    ly: float
    dock: DockStatus
    dock_name: str
    stations: List[JumpStation]
    # In 30 days, as far as the killmail feed watches the system.
    capitals_lost: int
    # Cyno ships lost in 30 days, by four hours of EVE time from 00:00.
    cyno_ships_lost: List[int]
    killers: List[JumpKiller]
    killer_count: int
    cyno_pilots: int = 0
    # When this route's cynos were asked for.
    asked: Optional[JumpAsked] = None
    # Systems that could be this stop instead; none for the destination.
    others: List[JumpOtherSystem]


class JumpAsk(Schema):
    id: int
    # The page's address for the route it was made for.
    query: str


class JumpAskedStop(Schema):
    system_name: str
    at: datetime
    asked: JumpAsked


class JumpOpenAsk(JumpAsk):
    """An ask that isn't for the route on the page, with what came of it."""

    stops: List[JumpAskedStop]


class JumpCynoShip(Schema):
    ship_name: str
    system_name: str


class JumpCynoPilot(Schema):
    character_id: int
    character_name: str
    can_be_asked: bool
    ships: List[JumpCynoShip]


class JumpRouteResponse(Schema):
    ship: JumpShip
    origin: Optional[JumpPoint] = None
    destination: Optional[JumpPoint] = None
    leaving: datetime
    fatigue: JumpFatigue
    # The pilot's jump skills aren't known, so level V is assumed.
    assumed_skills: bool
    range_ly: float
    # A supercarrier or titan: only a Keepstar lets it dock.
    needs_keepstar: bool = False
    # No capital can leave the station it is docked in.
    stuck: bool = False
    # The pilot asked to hear when it can.
    watching_undock: bool = False
    can_ask: bool = False
    # The ask for this very route, or the open one for another.
    ask: Optional[JumpAsk] = None
    other_ask: Optional[JumpOpenAsk] = None
    # Why there is no route.
    problem: Optional[
        Literal["highsec", "closed", "same_system", "no_route"]
    ] = None
    total_ly: float = 0
    fuel: int = 0
    fuel_name: str = ""
    plan: str = ""
    plans: List[JumpPlan] = []
    stops: List[JumpStop] = []
    map: List[JumpMapSystem] = []
