"""Home and Deployment theaters: where a feed alert goes.

Every system the feed watches is Home (``FeedMonitoredSystem.is_home``), in
one or more campaign deployments (``FeedDeploymentSystem``), or both.

| Theater | Alerts go to | Capital range from |
| --- | --- | --- |
| Home | channels with ``receive_capital_pings`` / ``receive_amarr_fleet_pings`` | Amamake |
| Deployment | the campaign's coordination intel channel | the campaign's staging system |

A system in both gets an alert in each place. Deployments come from
``campaigns.services.deployments``, imported lazily because campaigns
already imports feed.
"""

from __future__ import annotations

from dataclasses import dataclass

from feed.constants import (
    AMAMAKE_SOLAR_SYSTEM_ID,
    CAPITAL_PING_MAX_LIGHT_YEARS,
)
from feed.models import HOME_SCOPE, FeedDeploymentSystem, FeedMonitoredSystem

HOME_ANCHOR_NAME = "Amamake"


@dataclass(frozen=True)
class Theater:
    # "home" or "campaign:<id>"; the dedup key on the ping tables.
    scope: str
    campaign_id: int | None
    channel_ids: tuple[int, ...]
    # Capital watch anchor; None when the theater has no capital watch.
    anchor_system_id: int | None = None
    anchor_name: str = ""
    max_light_years: float | None = None
    # Shown in the alert footer for a deployment.
    campaign_name: str = ""
    campaign_url: str = ""

    @property
    def is_home(self) -> bool:
        return self.campaign_id is None


def campaign_scope(campaign_id: int) -> str:
    return f"campaign:{int(campaign_id)}"


def home_theater(channel_ids: list[int]) -> Theater:
    return Theater(
        scope=HOME_SCOPE,
        campaign_id=None,
        channel_ids=tuple(int(c) for c in channel_ids),
        anchor_system_id=AMAMAKE_SOLAR_SYSTEM_ID,
        anchor_name=HOME_ANCHOR_NAME,
        max_light_years=CAPITAL_PING_MAX_LIGHT_YEARS,
    )


def deployment_campaign_ids(solar_system_id: int) -> list[int]:
    return list(
        FeedDeploymentSystem.objects.filter(
            solar_system_id=int(solar_system_id)
        ).values_list("campaign_id", flat=True)
    )


def deployment_only_system_ids() -> set[int]:
    """Systems the feed watches only for a deployment, never for Home."""
    return set(
        FeedMonitoredSystem.objects.filter(is_home=False).values_list(
            "solar_system_id", flat=True
        )
    )


def is_home_system(solar_system_id: int) -> bool:
    """True unless the feed watches the system only for a deployment.

    A system the feed doesn't list at all (a capital kill near Amamake
    outside the warzone) counts as Home.
    """
    return not FeedMonitoredSystem.objects.filter(
        solar_system_id=int(solar_system_id), is_home=False
    ).exists()


def deployment_theaters(
    solar_system_id: int, *, capital_watch: bool = False
) -> list[Theater]:
    """The deployments this system belongs to that have somewhere to post.

    With ``capital_watch`` only deployments with a staging system count.
    """
    campaign_ids = deployment_campaign_ids(solar_system_id)
    if not campaign_ids:
        return []
    # pylint: disable-next=import-outside-toplevel
    from campaigns.services.deployments import theaters_for_campaigns

    return theaters_for_campaigns(campaign_ids, capital_watch=capital_watch)
