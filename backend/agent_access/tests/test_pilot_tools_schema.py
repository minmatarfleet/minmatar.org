"""Every tool a member can see must work in Claude, ChatGPT and Gemini:
plain names, plain-text descriptions and flat JSON Schema inputs."""

import re

from django.test import SimpleTestCase

from agent_access import pilot

NAME_RE = re.compile(r"^[a-z0-9_]{1,64}$")
MAX_DESCRIPTION = 1000
SCHEMA_KEYS = {"type", "properties", "required", "additionalProperties"}
PROPERTY_KEYS = {
    "type",
    "description",
    "enum",
    "minimum",
    "maximum",
    "minLength",
    "maxLength",
    "default",
}
SIMPLE_TYPES = {"string", "integer", "number", "boolean"}


def member_tools():
    return [
        t for t in pilot.ALL_TOOLS.values() if t.gate is not pilot.admin_only
    ]


class PilotToolSchemaTest(SimpleTestCase):
    def test_names_are_plain(self):
        for tool in pilot.ALL_TOOLS.values():
            with self.subTest(tool=tool.name):
                self.assertRegex(tool.name, NAME_RE)
                self.assertEqual(tool.definition["name"], tool.name)

    def test_descriptions_are_plain_text_under_the_limit(self):
        for tool in member_tools():
            text = tool.definition["description"]
            with self.subTest(tool=tool.name):
                self.assertTrue(text)
                self.assertLess(len(text), MAX_DESCRIPTION)
                self.assertNotRegex(text, r"[<>`*#\[\]]")

    def test_input_schemas_are_flat_and_simple(self):
        for tool in member_tools():
            schema = tool.definition["inputSchema"]
            with self.subTest(tool=tool.name):
                self.assertEqual(schema["type"], "object")
                self.assertLessEqual(set(schema), SCHEMA_KEYS)
                for name, spec in schema["properties"].items():
                    self.assertRegex(name, NAME_RE)
                    self.assertLessEqual(set(spec), PROPERTY_KEYS, name)
                    self.assertIn(spec["type"], SIMPLE_TYPES, name)
                    self.assertLess(
                        len(spec.get("description", "")), MAX_DESCRIPTION
                    )
                self.assertLessEqual(
                    set(schema.get("required", [])), set(schema["properties"])
                )

    def test_member_tools_are_checked_by_a_validating_runner(self):
        """Types, enums and ranges are enforced server-side for them."""
        for tool in member_tools():
            with self.subTest(tool=tool.name):
                self.assertTrue(tool.validate)
