import json
import sys
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from urllib.error import URLError

from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from handler import CepNotFound, UpstreamUnavailable, handle, lookup_viacep


ADDRESS = {"logradouro": "Praça da Sé", "bairro": "Sé", "localidade": "São Paulo", "uf": "SP"}


def request(cep="01001-000", token="access"):
    return {"requestContext": {"authorizer": {"jwt": {"claims": {"sub": "user", "token_use": token}}},
                               "requestId": "test"},
            "pathParameters": {"cep": cep}}


class MemoryCache:
    def __init__(self):
        self.items = {}

    def get_item(self, Key, ConsistentRead):
        assert ConsistentRead
        return {"Item": self.items[Key["cep"]]} if Key["cep"] in self.items else {}

    def put_item(self, Item):
        self.items[Item["cep"]] = Item


class LookupTests(unittest.TestCase):
    def setUp(self):
        self.cache = MemoryCache()
        self.provider = Mock(return_value=ADDRESS)

    def call(self, cep="01001-000", now=100, token="access"):
        result, outcome = handle(request(cep, token), self.cache, 60, self.provider, lambda: now)
        return result["statusCode"], json.loads(result["body"]), outcome

    def test_miss_hit_and_expiry(self):
        status, address, outcome = self.call()
        self.assertEqual((status, address["source"], outcome, address["cacheExpiresAt"]), (200, "viacep", "miss", 160))
        self.provider.assert_called_once_with("01001000")
        self.assertEqual(self.call("01001000", now=159)[2], "hit")
        self.provider.assert_called_once()
        self.assertEqual(self.call(now=160)[2], "miss")
        self.assertEqual(self.provider.call_count, 2)

    def test_validation_and_access_token(self):
        for value in ("1234567", "123456789", "0100A000", "01001 000", None):
            with self.subTest(value=value):
                self.assertEqual(self.call(value)[0], 400)
        self.assertEqual(self.call(token="id")[0], 403)
        self.provider.assert_not_called()

    def test_not_found_and_unavailable(self):
        self.provider.side_effect = CepNotFound
        self.assertEqual(self.call()[0], 404)
        self.provider.side_effect = UpstreamUnavailable
        self.assertEqual(self.call()[0], 503)
        self.assertEqual(self.cache.items, {})

    def test_valid_cache_survives_provider_outage(self):
        self.call()
        self.provider.side_effect = UpstreamUnavailable
        self.assertEqual(self.call(now=159)[2], "hit")
        self.assertEqual(self.call(now=160)[0], 503)

    def test_dynamodb_failure_does_not_trigger_more_external_requests(self):
        self.cache.get_item = Mock(side_effect=ClientError({"Error": {"Code": "ThrottlingException"}}, "GetItem"))
        self.assertEqual(self.call()[2], "cache_error")
        self.provider.assert_not_called()

    def test_successful_lookup_with_failed_cache_write(self):
        self.cache.put_item = Mock(side_effect=ClientError({"Error": {"Code": "ThrottlingException"}}, "PutItem"))
        status, body, outcome = self.call()
        self.assertEqual((status, outcome, body["cacheExpiresAt"]), (200, "cache_write_error", None))

    @patch("handler.urlopen")
    def test_via_cep_response_validation(self, open_url):
        def response(payload):
            open_url.return_value.__enter__.return_value.read.return_value = json.dumps(payload).encode()
        response({"cep": "01001-000", **ADDRESS})
        self.assertEqual(lookup_viacep("01001000")["localidade"], "São Paulo")
        self.assertEqual(open_url.call_args.kwargs["timeout"], 5)
        response({"erro": True})
        with self.assertRaises(CepNotFound):
            lookup_viacep("99999999")
        response({"cep": "22222-222", **ADDRESS})
        with self.assertRaises(UpstreamUnavailable):
            lookup_viacep("01001000")
        open_url.side_effect = URLError("simulated network failure")
        with self.assertRaises(UpstreamUnavailable):
            lookup_viacep("01001000")


if __name__ == "__main__":
    unittest.main()
