from django.test import SimpleTestCase

from agent_access import pilot
from app import contracts


class PilotToolsContractTest(SimpleTestCase):
    """The website's /mcp/ page lists the pilot MCP's tools by role, and its
    tests check that list against this committed copy (the website's CI does
    not check out the backend). After adding, renaming or regating a tool:

        UPDATE_CONTRACTS=1 python manage.py test agent_access.tests.test_pilot_tools_contract

    and commit the file. A tool the page still lists under the old name or the
    wrong role then fails the website's tests until the page is updated.
    """

    def test_committed_tools_are_current(self):
        tools = {
            name: {
                "gate": tool.gate.__name__,
                "admin": name in pilot.ADMIN_TOOLS_NAMES,
                "area": tool.area,
                "changes": tool.changes,
            }
            for name, tool in pilot.ALL_TOOLS.items()
        }
        contracts.check(
            self, contracts.WEB / "agent_pilot_tools.json", {"tools": tools}
        )
