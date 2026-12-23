from unittest.mock import MagicMock, patch

from aiopenapi3.errors import HTTPClientError, HTTPServerError, RequestError
from django.test import SimpleTestCase

from eveonline import client as esi_client


def _server_error(status):
    return HTTPServerError(status, {}, None)


def _page_operation(result=None, error=None):
    operation = MagicMock()
    if error is not None:
        operation.result.side_effect = error
    else:
        operation.result.return_value = result
    return operation


@patch("eveonline.client.time.sleep")
@patch("eveonline.client.esi_provider")
class StructureOrdersPageRetryTest(SimpleTestCase):
    def _market(self, esi_provider, *operations):
        market = esi_provider.client.Market.GetMarketsStructuresStructureId
        market.side_effect = list(operations)
        return market

    def test_retries_a_504_then_returns_the_page(self, esi_provider, sleep):
        response = MagicMock(headers={"X-Pages": "3"})
        market = self._market(
            esi_provider,
            _page_operation(error=_server_error(504)),
            _page_operation(result=([{"order_id": 1}], response)),
        )

        # pylint: disable-next=protected-access
        data, headers = esi_client._structure_orders_page(1, "token", 2)

        self.assertEqual(data, [{"order_id": 1}])
        self.assertEqual(headers, {"X-Pages": "3"})
        self.assertEqual(market.call_count, 2)
        market.assert_called_with(structure_id=1, token="token", page=2)
        sleep.assert_called_once()

    def test_retries_a_timeout(self, esi_provider, sleep):
        response = MagicMock(headers={})
        market = self._market(
            esi_provider,
            _page_operation(error=RequestError(None, None, None, None)),
            _page_operation(result=([], response)),
        )

        # pylint: disable-next=protected-access
        esi_client._structure_orders_page(1, "token", 1)

        self.assertEqual(market.call_count, 2)

    def test_gives_up_after_three_attempts(self, esi_provider, sleep):
        market = self._market(
            esi_provider,
            *[_page_operation(error=_server_error(503)) for _ in range(3)],
        )

        with self.assertRaises(HTTPServerError):
            # pylint: disable-next=protected-access
            esi_client._structure_orders_page(1, "token", 1)

        self.assertEqual(market.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    def test_does_not_retry_a_client_error(self, esi_provider, sleep):
        market = self._market(
            esi_provider,
            _page_operation(error=HTTPClientError(403, {}, None)),
        )

        with self.assertRaises(HTTPClientError):
            # pylint: disable-next=protected-access
            esi_client._structure_orders_page(1, "token", 1)

        self.assertEqual(market.call_count, 1)
        sleep.assert_not_called()

    def test_does_not_retry_a_500(self, esi_provider, sleep):
        market = self._market(
            esi_provider,
            _page_operation(error=_server_error(500)),
        )

        with self.assertRaises(HTTPServerError):
            # pylint: disable-next=protected-access
            esi_client._structure_orders_page(1, "token", 1)

        self.assertEqual(market.call_count, 1)


class StructureOrdersPagesTest(SimpleTestCase):
    @patch("eveonline.client._structure_orders_page")
    @patch("eveonline.client.Token.get_token")
    def test_reads_every_page_into_one_book(self, get_token, fetch_page):
        token = MagicMock()
        token.valid_access_token.return_value = "access-token-string"
        token.character_id = 634915984
        get_token.return_value = token
        fetch_page.side_effect = [
            ([{"order_id": 1}], {"X-Pages": "2"}),
            ([{"order_id": 2}], {"X-Pages": "2"}),
        ]

        books = list(
            esi_client.EsiClient(634915984).get_structure_market_orders_pages(
                1
            )
        )

        self.assertEqual(books, [[{"order_id": 1}, {"order_id": 2}]])
        self.assertEqual(
            [c.args[2] for c in fetch_page.call_args_list], [1, 2]
        )

    @patch("eveonline.client._structure_orders_page")
    @patch("eveonline.client.Token.get_token")
    def test_yields_nothing_for_an_empty_book(self, get_token, fetch_page):
        token = MagicMock()
        token.valid_access_token.return_value = "access-token-string"
        token.character_id = 634915984
        get_token.return_value = token
        fetch_page.return_value = ([], {})

        books = list(
            esi_client.EsiClient(634915984).get_structure_market_orders_pages(
                1
            )
        )

        self.assertEqual(books, [])
        fetch_page.assert_called_once()
