"""django-esi checks EVE SSO access tokens with backend/vendor/python-jose."""

import json
import time
from unittest.mock import patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import SimpleTestCase
from esi.models import Token
from jwt.algorithms import RSAAlgorithm

ISSUER = "https://login.eveonline.com"


class EsiTokenCheckTestCase(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.key = rsa.generate_private_key(65537, 2048)
        cls.other_key = rsa.generate_private_key(65537, 2048)
        jwk = json.loads(RSAAlgorithm.to_jwk(cls.key.public_key()))
        # The set EVE publishes: the RSA key among others.
        cls.key_set = {
            "keys": [
                {**jwk, "alg": "RS256", "kid": "JWT-Signature-Key"},
                {"alg": "ES256", "kid": "other", "kty": "EC"},
            ]
        }

    def claims(self, **changes):
        now = int(time.time())
        claims = {
            "scp": ["publicData"],
            "jti": "998e12c7-3241-43c5-8355-2c48822e0a1b",
            "kid": "JWT-Signature-Key",
            "sub": "CHARACTER:EVE:123123",
            "azp": "my3rdpartyclientid",
            "tenant": "tranquility",
            "tier": "live",
            "region": "world",
            "aud": ["my3rdpartyclientid", "EVE Online"],
            "name": "Some Bloke",
            "owner": "8PmzCeTKb4VFUDrHLc/AeZXDSWM=",
            "exp": now + 1200,
            "iat": now,
            "iss": ISSUER,
        }
        claims.update(changes)
        return {k: v for k, v in claims.items() if v is not None}

    def check(self, token):
        with patch("esi.managers.requests.get") as get:
            get.return_value.json.return_value = self.key_set
            return Token.objects.validate_access_token(token)

    def signed(self, key=None, **changes):
        return jwt.encode(
            self.claims(**changes), key or self.key, algorithm="RS256"
        )

    def test_a_token_from_eve_is_read(self):
        data = self.check(self.signed())

        self.assertEqual(data["character_id"], 123123)
        self.assertEqual(data["token_type"], "character")
        self.assertEqual(data["name"], "Some Bloke")
        self.assertEqual(data["scp"], ["publicData"])

    def test_both_issuer_spellings_are_accepted(self):
        self.assertIsNotNone(
            self.check(self.signed(iss="login.eveonline.com"))
        )

    def test_a_token_issued_by_a_clock_slightly_ahead_is_accepted(self):
        self.assertIsNotNone(
            self.check(self.signed(iat=int(time.time()) + 30))
        )

    def test_a_token_that_does_not_pass_is_refused(self):
        refused = {
            "expired": self.signed(exp=int(time.time()) - 5),
            "another issuer": self.signed(iss="https://example.com"),
            "no issuer": self.signed(iss=None),
            "another audience": self.signed(aud=["someone else"]),
            "no audience": self.signed(aud=None),
            "signed by another key": self.signed(key=self.other_key),
            "not a token": "nonsense",
        }
        for why, token in refused.items():
            with self.subTest(why):
                self.assertIsNone(self.check(token))

    def test_only_the_algorithm_eve_uses_is_accepted(self):
        for algorithm, key in (
            ("HS256", "a shared secret" * 4),
            ("none", None),
        ):
            with self.subTest(algorithm):
                token = jwt.encode(self.claims(), key, algorithm=algorithm)
                self.assertIsNone(self.check(token))
