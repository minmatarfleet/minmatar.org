from unittest.mock import MagicMock, patch

from django.core.cache import cache
from django.test import SimpleTestCase
from esi.exceptions import (
    ESIBucketLimitException,
    ESIErrorLimitException,
    HTTPClientError,
)
from esi.rate_limiting import ESIRateLimitBucket

from campaigns.services import esi_gate
from eveonline import esi_budget
from eveonline.client import (
    ERROR_CALLING_ESI,
    RATE_LIMITED,
    SUCCESS,
    EsiClient,
    EsiResponse,
)


class EsiClientTest(SimpleTestCase):
    """Test what we can of the EsiClient"""

    def test_response_error(self):
        response = EsiResponse(response_code=500, data="Boom!")

        self.assertRaises(ValueError, response.results)

    @patch("eveonline.client.Token.get_token")
    def test_valid_token_returns_token_object(self, get_token_mock):
        token = MagicMock()
        token.valid_access_token.return_value = "access-token-string"
        token.character_id = 634915984
        get_token_mock.return_value = token

        client = EsiClient(634915984)
        # pylint: disable-next=protected-access
        result, status = client._valid_token(["esi-fleets.write_fleet.v1"])

        self.assertEqual(status, SUCCESS)
        self.assertIs(result, token)
        token.valid_access_token.assert_called_once()

    def test_bearer_headers_uses_access_token_string(self):
        token = MagicMock()
        token.valid_access_token.return_value = "access-token-string"

        # pylint: disable-next=protected-access
        headers = EsiClient._bearer_headers(token)

        self.assertEqual(
            headers, {"Authorization": "Bearer access-token-string"}
        )

    @patch("eveonline.client.Token.get_token")
    def test_get_corporation_contracts_disables_etag(self, get_token_mock):
        token = MagicMock()
        token.valid_access_token.return_value = "access-token-string"
        token.character_id = 634915984
        get_token_mock.return_value = token

        client = EsiClient(634915984)
        operation = MagicMock()
        contracts = MagicMock()
        contracts.GetCorporationsCorporationIdContracts.return_value = (
            operation
        )

        with patch("eveonline.client.esi_provider") as provider, patch.object(
            EsiClient,
            "_operation_results",
            return_value=EsiResponse(SUCCESS),
        ) as op_results:
            provider.client.Contracts = contracts
            response = client.get_corporation_contracts(98705678)

        contracts.GetCorporationsCorporationIdContracts.assert_called_once_with(
            corporation_id=98705678,
            token=token,
        )
        op_results.assert_called_once_with(operation, use_etag=False)
        self.assertEqual(response.response_code, SUCCESS)

    @patch("eveonline.client.Token.get_token")
    def test_get_corporation_contract_items_disables_etag(
        self, get_token_mock
    ):
        token = MagicMock()
        token.valid_access_token.return_value = "access-token-string"
        token.character_id = 634915984
        get_token_mock.return_value = token

        client = EsiClient(634915984)
        operation = MagicMock()
        contracts = MagicMock()
        contracts.GetCorporationsCorporationIdContractsContractIdItems.return_value = (
            operation
        )

        with patch("eveonline.client.esi_provider") as provider, patch.object(
            EsiClient,
            "_operation_results",
            return_value=EsiResponse(SUCCESS),
        ) as op_results:
            provider.client.Contracts = contracts
            response = client.get_corporation_contract_items(98705678, 123)

        contracts.GetCorporationsCorporationIdContractsContractIdItems.assert_called_once_with(
            corporation_id=98705678,
            contract_id=123,
            token=token,
        )
        op_results.assert_called_once_with(operation, use_etag=False)
        self.assertEqual(response.response_code, SUCCESS)

    def test_resolve_universe_ids_returns_the_object(self):
        # POST /universe/ids answers one object; results() wrapped it in a
        # list and broke the intel Local lookup.
        operation = MagicMock()
        operation.result.return_value = {
            "characters": [{"id": 634915984, "name": "BearThatCares"}]
        }
        operation.results.return_value = [operation.result.return_value]
        with patch("eveonline.client.esi_provider") as provider, patch(
            "eveonline.client.live_esi_allowed", return_value=True
        ):
            provider.client.Universe.PostUniverseIds.return_value = operation
            response = EsiClient(None).resolve_universe_ids(["BearThatCares"])

        self.assertEqual(response.results()["characters"][0]["id"], 634915984)

    @patch("eveonline.client.Token.get_token")
    def test_update_fleet_details_passes_token_object(self, get_token_mock):
        token = MagicMock()
        token.valid_access_token.return_value = "access-token-string"
        token.character_id = 634915984
        get_token_mock.return_value = token

        client = EsiClient(634915984)
        operation = MagicMock()
        fleets = MagicMock()
        fleets.PutFleetsFleetId.return_value = operation

        with patch("eveonline.client.esi_provider") as provider, patch.object(
            EsiClient,
            "_operation_result",
            return_value=EsiResponse(SUCCESS),
        ) as op_result:
            provider.client.Fleets = fleets
            response = client.update_fleet_details(
                1236712292315, {"motd": "hello"}
            )

        fleets.PutFleetsFleetId.assert_called_once_with(
            fleet_id=1236712292315,
            body={"motd": "hello"},
            token=token,
        )
        op_result.assert_called_once_with(operation, use_etag=False)
        self.assertEqual(response.response_code, SUCCESS)

    def test_operation_results_defaults_use_etag_false(self):
        client = EsiClient(634915984)
        operation = MagicMock()
        operation.results.return_value = [{"contract_id": 1}]
        operation.operation.operationId = "GetCharactersCharacterIdContracts"

        # pylint: disable-next=protected-access
        response = client._operation_results(operation)

        operation.results.assert_called_once_with(use_etag=False)
        self.assertEqual(response.response_code, SUCCESS)
        self.assertEqual(response.results(), [{"contract_id": 1}])

    def test_operation_result_defaults_use_etag_false(self):
        client = EsiClient(634915984)
        operation = MagicMock()
        operation.result.return_value = {"fleet_id": 1}
        operation.operation.operationId = "GetFleetsFleetId"

        # pylint: disable-next=protected-access
        response = client._operation_result(operation)

        operation.result.assert_called_once_with(use_etag=False)
        self.assertEqual(response.response_code, SUCCESS)
        self.assertEqual(response.results(), {"fleet_id": 1})

    @patch("eveonline.client.Token.get_token")
    def test_get_character_contracts_uses_operation_results(
        self, get_token_mock
    ):
        token = MagicMock()
        token.valid_access_token.return_value = "access-token-string"
        token.character_id = 634915984
        get_token_mock.return_value = token

        client = EsiClient(634915984)
        operation = MagicMock()
        contracts = MagicMock()
        contracts.GetCharactersCharacterIdContracts.return_value = operation

        with patch("eveonline.client.esi_provider") as provider, patch.object(
            EsiClient,
            "_operation_results",
            return_value=EsiResponse(SUCCESS, data=[]),
        ) as op_results:
            provider.client.Contracts = contracts
            response = client.get_character_contracts()

        contracts.GetCharactersCharacterIdContracts.assert_called_once_with(
            character_id=634915984,
            token=token,
        )
        # Wrapper applies use_etag=False; callers need not pass it.
        op_results.assert_called_once_with(operation)
        self.assertEqual(response.response_code, SUCCESS)

    @patch("eveonline.client.Token.get_token")
    def test_get_character_assets_disables_etag(self, get_token_mock):
        token = MagicMock()
        token.valid_access_token.return_value = "access-token-string"
        token.character_id = 634915984
        get_token_mock.return_value = token

        client = EsiClient(634915984)
        operation = MagicMock()
        operation.results.return_value = [{"item_id": 1}]
        assets = MagicMock()
        assets.GetCharactersCharacterIdAssets.return_value = operation

        with patch("eveonline.client.esi_provider") as provider:
            provider.client.Assets = assets
            response = client.get_character_assets()

        operation.results.assert_called_once_with(use_etag=False)
        self.assertEqual(response.response_code, SUCCESS)
        self.assertEqual(response.results(), [{"item_id": 1}])

    def test_operation_result_preserves_underlying_exception(self):
        client = EsiClient(634915984)
        operation = MagicMock()
        operation.result.side_effect = AttributeError(
            "'str' object has no attribute 'character_id'"
        )
        operation.operation.operationId = "PutFleetsFleetId"

        # pylint: disable-next=protected-access
        response = client._operation_result(operation)

        self.assertEqual(response.response_code, ERROR_CALLING_ESI)
        self.assertIsInstance(response.response, AttributeError)
        self.assertIn("character_id", str(response.response))
        operation.result.assert_called_once_with(use_etag=False)

    def test_operation_result_preserves_http_client_error_status(self):
        client = EsiClient(634915984)
        operation = MagicMock()
        operation.result.side_effect = HTTPClientError(
            404, {}, {"error": "Character has been deleted!"}
        )
        operation.operation.operationId = "GetCharactersDetail"

        # pylint: disable-next=protected-access
        response = client._operation_result(operation)

        self.assertEqual(response.response_code, 404)
        self.assertIsInstance(response.response, HTTPClientError)

    def test_operation_result_maps_error_limit_to_420(self):
        client = EsiClient(634915984)
        operation = MagicMock()
        operation.result.side_effect = ESIErrorLimitException(reset=12)
        operation.operation.operationId = "GetCharactersDetail"

        # pylint: disable-next=protected-access
        response = client._operation_result(operation)

        self.assertEqual(response.response_code, 420)
        self.assertIsInstance(response.response, ESIErrorLimitException)

    def test_operation_results_maps_error_limit_to_420(self):
        client = EsiClient(634915984)
        operation = MagicMock()
        operation.results.side_effect = ESIErrorLimitException(reset=12)
        operation.operation.operationId = (
            "GetCharactersCharacterIdCorporationhistory"
        )

        # pylint: disable-next=protected-access
        response = client._operation_results(operation)

        self.assertEqual(response.response_code, 420)
        self.assertIsInstance(response.response, ESIErrorLimitException)

    def test_operation_results_preserves_http_client_error_status(self):
        client = EsiClient(634915984)
        operation = MagicMock()
        operation.results.side_effect = HTTPClientError(
            404, {}, {"error": "x"}
        )
        operation.operation.operationId = (
            "GetCorporationsCorporationIdAlliancehistory"
        )

        # pylint: disable-next=protected-access
        response = client._operation_results(operation)

        self.assertEqual(response.response_code, 404)
        self.assertIsInstance(response.response, HTTPClientError)

    def test_error_text_includes_underlying_exception_for_906(self):
        response = EsiResponse(
            response_code=ERROR_CALLING_ESI,
            response=RuntimeError("upstream boom"),
        )
        text = response.error_text()
        self.assertIn("906", text)
        self.assertIn("upstream boom", text)

    def test_operation_result_unwraps_one_element_list(self):
        client = EsiClient(634915984)
        operation = MagicMock()
        operation.result.return_value = [
            {"name": "Gankproof Dex", "corporation_id": 1}
        ]

        # pylint: disable-next=protected-access
        response = client._operation_result(operation)

        self.assertEqual(response.response_code, SUCCESS)
        self.assertEqual(response.results()["name"], "Gankproof Dex")
        self.assertIsInstance(response.results(), dict)

    @patch("eveonline.esi_http.requests.request")
    @patch("eveonline.client.Token.get_token")
    def test_notifications_send_cached_etag_and_keep_304(
        self, get_token_mock, get_mock
    ):
        cache.clear()
        esi_gate.remember_notification_etag(634915984, 'W/"abc"')
        token = MagicMock()
        token.valid_access_token.return_value = "access-token-string"
        get_token_mock.return_value = token
        http = MagicMock()
        http.status_code = 304
        http.headers = {"ETag": 'W/"abc"'}
        get_mock.return_value = http

        response = EsiClient(634915984).get_character_notifications()

        self.assertEqual(response.response_code, 304)
        self.assertIs(response.response, http)
        self.assertIsNone(response.data)
        headers = get_mock.call_args.kwargs["headers"]
        self.assertEqual(headers["If-None-Match"], 'W/"abc"')


class EsiBucketLimitTest(SimpleTestCase):
    """django-esi refuses a call locally when its bucket is empty."""

    def setUp(self):
        cache.clear()
        self.bucket = ESIRateLimitBucket("corp-contract:2118840902", 600, 900)

    def _operation(self):
        operation = MagicMock()
        operation.bucket = self.bucket
        operation.operation.operationId = (
            "GetCorporationsCorporationIdContractsContractIdItems"
        )
        return operation

    def test_empty_bucket_answers_429_and_holds_the_bucket(self):
        operation = self._operation()
        operation.results.side_effect = ESIBucketLimitException(
            self.bucket, 840
        )

        with self.assertNoLogs("eveonline.client", level="WARNING"):
            # pylint: disable-next=protected-access
            response = EsiClient(2118840902)._operation_results(operation)

        self.assertEqual(response.response_code, RATE_LIMITED)
        self.assertTrue(response.rate_limited())
        self.assertFalse(response.success())
        self.assertEqual(response.retry_after, 840)
        remaining = esi_gate.pause_remaining("corp-contract", 2118840902)
        self.assertGreater(remaining, 800)
        # A refusal is not an ESI response: the error budget is untouched.
        self.assertEqual(esi_gate.error_budget(), 100)

    def test_held_bucket_is_not_called_again(self):
        esi_gate.pause("corp-contract", 2118840902, 600)
        operation = self._operation()

        # pylint: disable-next=protected-access
        response = EsiClient(2118840902)._operation_results(operation)
        # pylint: disable-next=protected-access
        single = EsiClient(2118840902)._operation_result(operation)

        operation.results.assert_not_called()
        operation.result.assert_not_called()
        self.assertTrue(response.rate_limited())
        self.assertTrue(single.rate_limited())
        self.assertGreater(response.retry_after, 0)

    def test_app_wide_hold_is_left_to_django_esi(self):
        esi_gate.pause(None, None, 600)
        operation = self._operation()
        operation.results.return_value = []

        # pylint: disable-next=protected-access
        response = EsiClient(2118840902)._operation_results(operation)

        operation.results.assert_called_once()
        self.assertEqual(response.response_code, SUCCESS)

    def test_other_characters_bucket_is_not_held(self):
        esi_gate.pause("corp-contract", 90000001, 600)
        operation = self._operation()
        operation.results.return_value = [{"type_id": 34, "quantity": 1}]

        # pylint: disable-next=protected-access
        response = EsiClient(2118840902)._operation_results(operation)

        self.assertEqual(response.response_code, SUCCESS)
        self.assertEqual(response.results(), [{"type_id": 34, "quantity": 1}])

    def test_local_refusal_is_not_charged_as_an_esi_429(self):
        operation = self._operation()
        operation.results.side_effect = ESIBucketLimitException(
            self.bucket, 840
        )
        # pylint: disable-next=protected-access
        refused = EsiClient(2118840902)._operation_results(operation)
        # pylint: disable-next=protected-access
        held = EsiClient(2118840902)._operation_results(operation)

        with self.assertNoLogs("eveonline.esi_budget", level="WARNING"):
            esi_gate.note_response("corp-contract", 2118840902, refused)
            esi_gate.note_response("corp-contract", 2118840902, held)

        self.assertTrue(refused.refused_locally)
        self.assertTrue(held.refused_locally)
        self.assertEqual(esi_gate.error_budget(), 100)
        self.assertTrue(esi_gate.can_spend("char-killmail", 2118840902))
        # The hold stays django-esi's wait, not DEFAULT_RETRY_AFTER.
        self.assertGreater(
            esi_gate.pause_remaining("corp-contract", 2118840902), 800
        )
        # No tokens spent on the bucket.
        self.assertIsNone(
            # pylint: disable-next=protected-access
            cache.get(esi_budget._bucket_key("corp-contract", 2118840902))
        )

    def test_real_429_is_still_charged(self):
        before = esi_gate.error_budget()
        esi_gate.note_response(
            "char-killmail", 2118840902, EsiResponse(RATE_LIMITED)
        )
        self.assertEqual(esi_gate.error_budget(), before - 1)
        self.assertGreater(
            esi_gate.pause_remaining("char-killmail", 2118840902), 0
        )
