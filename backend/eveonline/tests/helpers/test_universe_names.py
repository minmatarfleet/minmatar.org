"""resolve_names: ESI /universe/names/ in batches, safe against its
whole-batch 404."""

from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from eveonline.client import EsiResponse
from eveonline.helpers import universe_names
from eveonline.helpers.universe_names import resolve_names


def _row(entity_id):
    return {
        "id": entity_id,
        "name": f"Name {entity_id}",
        "category": "character",
    }


def _client(unknown=()):
    """A fake EsiClient: 404 for the whole call when any id is unknown, as
    ESI does. ``client.calls`` lists the batches asked for, in order."""
    client = MagicMock()
    client.calls = []

    def resolve(ids):
        client.calls.append(list(ids))
        if any(i in unknown for i in ids):
            return EsiResponse(response_code=404)
        return EsiResponse(response_code=200, data=[_row(i) for i in ids])

    client.resolve_universe_names.side_effect = resolve
    return client


class ResolveNamesTests(SimpleTestCase):
    def setUp(self):
        available = patch.object(
            universe_names, "esi_available", return_value=True
        )
        self.available = available.start()
        self.addCleanup(available.stop)

    def test_ids_are_read_as_ints_once_each_in_the_order_given(self):
        """Repeats, strings, zero and negative ids never reach ESI: a
        repeat wastes a slot, and an id that can't exist would 404 the
        whole batch."""
        client = _client()

        answered = resolve_names(["7", 3, 7, 0, -1, "3", 5], client)

        self.assertEqual(client.calls, [[7, 3, 5]])
        self.assertEqual(list(answered), [7, 3, 5])
        self.assertEqual(answered[7], _row(7))

    def test_any_iterable_of_ids_is_accepted(self):
        client = _client()

        resolve_names((i for i in (2, 1, 2)), client)

        self.assertEqual(client.calls, [[2, 1]])

    def test_nothing_to_ask_makes_no_call(self):
        client = _client()

        self.assertEqual(resolve_names([0, -3], client), {})
        self.assertEqual(resolve_names([], client), {})

        client.resolve_universe_names.assert_not_called()

    def test_batches_are_asked_in_the_order_given(self):
        client = _client()

        with patch.object(universe_names, "UNIVERSE_NAMES_CHUNK", 2):
            answered = resolve_names([1, 2, 3, 4, 5], client)

        self.assertEqual(client.calls, [[1, 2], [3, 4], [5]])
        self.assertEqual(list(answered), [1, 2, 3, 4, 5])

    def test_a_404_batch_is_split_first_half_first(self):
        """Depth first and in input order: the first half of a split batch
        is finished before the second, and before the next batch."""
        client = _client(unknown={3})

        with patch.object(universe_names, "UNIVERSE_NAMES_CHUNK", 4):
            answered = resolve_names([1, 2, 3, 4, 5, 6], client)

        self.assertEqual(
            client.calls,
            [[1, 2, 3, 4], [1, 2], [3, 4], [3], [4], [5, 6]],
        )
        self.assertIsNone(answered[3])
        self.assertEqual(
            {i: row["name"] for i, row in answered.items() if row},
            {i: f"Name {i}" for i in (1, 2, 4, 5, 6)},
        )

    def test_the_404_cap_stops_at_the_earliest_ids(self):
        """With every id unknown, the cap is spent isolating the first ids
        given; the rest are left unanswered for the next run."""
        client = _client(unknown=set(range(1, 9)))

        answered = resolve_names(list(range(1, 9)), client, max_not_found=5)

        self.assertEqual(
            client.calls,
            [[1, 2, 3, 4, 5, 6, 7, 8], [1, 2, 3, 4], [1, 2], [1], [2]],
        )
        self.assertEqual(answered, {1: None, 2: None})

    def test_calls_for_one_batch_are_bounded_by_the_404_cap(self):
        """At most 2 * max_not_found - 1 calls for one batch: each 404 but
        the last adds two half batches."""
        ids = list(range(1, 1001))
        for unknown in ({1000}, {250, 1000}, set(ids[::2]), set(ids)):
            with self.subTest(unknown=len(unknown)):
                client = _client(unknown=unknown)

                resolve_names(ids, client, max_not_found=12)

                not_found = sum(
                    1
                    for call in client.calls
                    if any(i in unknown for i in call)
                )
                self.assertLessEqual(not_found, 12)
                self.assertLessEqual(len(client.calls), 23)

    def test_a_200_that_is_not_a_list_answers_nothing(self):
        client = MagicMock()
        client.resolve_universe_names.return_value = EsiResponse(
            response_code=200, data={"error": "unexpected"}
        )

        with patch.object(universe_names, "UNIVERSE_NAMES_CHUNK", 2):
            answered = resolve_names([1, 2, 3], client)

        self.assertEqual(answered, {})
        client.resolve_universe_names.assert_called_once_with([1, 2])

    def test_an_empty_200_does_not_mark_the_batch_unknown(self):
        """ESI names every id of a 200. One without rows answered nothing:
        no id is reported as having no name, and the run stops there."""
        client = MagicMock()
        client.resolve_universe_names.return_value = EsiResponse(
            response_code=200, data=[]
        )

        with patch.object(universe_names, "UNIVERSE_NAMES_CHUNK", 2):
            answered = resolve_names([1, 2, 3], client)

        self.assertEqual(answered, {})
        client.resolve_universe_names.assert_called_once_with([1, 2])

    def test_an_id_missing_from_a_200_with_rows_has_no_name(self):
        client = MagicMock()
        client.resolve_universe_names.return_value = EsiResponse(
            response_code=200, data=[_row(1)]
        )

        self.assertEqual(resolve_names([1, 2], client), {1: _row(1), 2: None})

    def test_a_failure_other_than_404_stops_and_keeps_what_was_answered(self):
        client = MagicMock()
        client.resolve_universe_names.side_effect = [
            EsiResponse(response_code=200, data=[_row(1), _row(2)]),
            EsiResponse(response_code=502),
        ]

        with patch.object(universe_names, "UNIVERSE_NAMES_CHUNK", 2):
            answered = resolve_names([1, 2, 3, 4, 5, 6], client)

        self.assertEqual(list(answered), [1, 2])
        self.assertEqual(client.resolve_universe_names.call_count, 2)

    def test_no_call_while_esi_is_unavailable(self):
        self.available.return_value = False
        client = _client()

        self.assertEqual(resolve_names([1, 2], client), {})

        client.resolve_universe_names.assert_not_called()
