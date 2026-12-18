"""
This module tests the User-Agent that :class:`WorldBankCommodities` sends.

No network: the headers are read off a prepared request, which is what the
session would put on the wire.
"""

from __future__ import annotations  # For postponed evaluation of annotations

import requests  # For preparing a request to inspect

from worldbank_commodities import WorldBankCommodities  # For the client under test
from worldbank_commodities import client as client_module  # For the expected User-Agent

_URL = "https://thedocs.worldbank.org/en/doc/abc/CMO-Historical-Data-Monthly.xlsx"


def _sent_user_agent(client: WorldBankCommodities) -> str | bytes:
    """This function returns the User-Agent the client's session would send."""
    prepared = client.session.prepare_request(requests.Request("GET", _URL))
    return prepared.headers["User-Agent"]


def test_own_session_sends_the_browser_like_user_agent() -> None:
    """This function checks that a client that builds its own session replaces the requests default."""
    client = WorldBankCommodities()
    assert _sent_user_agent(client) == client_module._USER_AGENT


def test_untouched_caller_session_sends_the_browser_like_user_agent() -> None:
    """This function checks that a caller's session still on the requests default is replaced too."""
    client = WorldBankCommodities(session=requests.Session())
    assert _sent_user_agent(client) == client_module._USER_AGENT


def test_caller_user_agent_is_kept() -> None:
    """This function checks that a User-Agent the caller set, in any letter case, is left alone."""
    session = requests.Session()
    session.headers["user-agent"] = "my-pipeline/2.0"
    client = WorldBankCommodities(session=session)
    assert _sent_user_agent(client) == "my-pipeline/2.0"


def test_missing_user_agent_is_filled_in() -> None:
    """This function checks that a caller's session with no User-Agent at all gets the browser-like one."""
    session = requests.Session()
    del session.headers["User-Agent"]
    client = WorldBankCommodities(session=session)
    assert _sent_user_agent(client) == client_module._USER_AGENT
