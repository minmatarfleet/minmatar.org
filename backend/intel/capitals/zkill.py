"""zKill reads for the capital pilot database, one request at a time."""

from __future__ import annotations

import logging
import time

import requests

from feed.helpers.zkill_client import ZKILL_API_BASE, zkill_get
from intel.capitals.constants import (
    MAX_PAGES,
    ZKILL_PAGE_SIZE,
    ZKILL_SLEEP_SECONDS,
)

logger = logging.getLogger(__name__)


class ZkillUnavailable(Exception):
    """zKill didn't answer; whatever was read so far is kept."""


class ZkillThrottled(Exception):
    """zKill is limiting or has banned us: ask nothing more this run."""


class ZkillRejected(Exception):
    """zKill answered, but not with what this one path should give."""


def fetch(path: str):
    try:
        response = zkill_get(f"{ZKILL_API_BASE}/{path}/")
        response.raise_for_status()
        data = response.json()
    except requests.HTTPError as error:
        if getattr(error.response, "status_code", None) in (403, 429):
            raise ZkillThrottled(path) from error
        raise ZkillUnavailable(path) from error
    except (requests.RequestException, ValueError) as error:
        raise ZkillUnavailable(path) from error
    finally:
        time.sleep(ZKILL_SLEEP_SECONDS)
    if isinstance(data, dict) and "error" in data:
        raise ZkillRejected(path)
    return data


def fetch_page(path: str) -> list[dict]:
    data = fetch(path)
    if not isinstance(data, list):
        raise ZkillRejected(path)
    # A listing of bare ids and hashes would record no pilot and no error.
    if any(
        not isinstance(mail, dict) or "victim" not in mail for mail in data
    ):
        raise ZkillRejected(path)
    return data


def fetch_mails(path: str) -> list[dict]:
    """Every page under ``path``."""
    mails: list[dict] = []
    for page in range(1, MAX_PAGES + 1):
        batch = fetch_page(f"{path}/page/{page}")
        mails += batch
        if len(batch) < ZKILL_PAGE_SIZE:
            break
    else:
        logger.warning("%s has over %d pages; the rest is left", path, page)
    return mails
