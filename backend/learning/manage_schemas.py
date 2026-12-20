from ninja import Schema


class ManageLearningSchema(Schema):
    id: int
    slug: str
    title: str
    summary: str
    url: str
    content_kind: str
    thumbnail_url: str
    estimated_minutes: int | None = None
    published: bool
    # The first certificate the guide is a step of (by certificate order),
    # and its 1-based step there; empty when it is in none.
    certificate_slug: str = ""
    certificate_title: str = ""
    certificate_step: int | None = None
    certificate_count: int = 0


class ManageLearningRequest(Schema):
    slug: str
    title: str
    summary: str = ""
    url: str
    content_kind: str = "guide"
    thumbnail_url: str = ""
    estimated_minutes: int | None = None
    published: bool = True


class ManageCertificateSchema(Schema):
    id: int
    slug: str
    title: str
    summary: str
    published: bool
    sort_order: int
    personas: list[str]
    learning_slugs: list[str]
    award_count: int


class ManageCertificateRequest(Schema):
    slug: str
    title: str
    summary: str = ""
    published: bool = True
    sort_order: int = 0
    personas: list[str] = []
    learning_slugs: list[str] = []


class ManageCertificateOrderRequest(Schema):
    slugs: list[str]


class ManageAwardRequest(Schema):
    # The pilot, by any of their characters' names (#3458).
    character_name: str = ""
    # Older callers: the site username, used when no character name is sent.
    username: str = ""
    certificate_slug: str
    reason: str


class ManageAwardResponse(Schema):
    username: str
    certificate_slug: str
    awarded: bool


class ManageOnboardingSchema(Schema):
    program_type: str
    label: str
    version: str
    acknowledgments: int


class ManageSkillLine(Schema):
    name: str
    level: int


class ManageSkillPlanLink(Schema):
    id: int
    plan_id: int
    plan_name: str
    kind: str
    doctrine_id: int | None = None
    doctrine_name: str = ""
    fitting_id: int | None = None
    fitting_name: str = ""


class ManageSkillsetSchema(Schema):
    id: int
    name: str
    total_skill_points: int
    skills: list[ManageSkillLine]
    # False once retired: hidden from pilots, can't be newly linked.
    active: bool = True
    links: list[ManageSkillPlanLink] = []


class ManageSkillsetRequest(Schema):
    name: str
    skills: list[ManageSkillLine]
    total_skill_points: int | None = None
    # None leaves it as it is; false retires the plan, true restores it.
    active: bool | None = None


class ManageSkillSearchResult(Schema):
    name: str
