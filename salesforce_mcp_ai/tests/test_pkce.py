import re
import unittest

from salesforce_mcp_ai.utils.pkce import generate_code_challenge, generate_code_verifier


class TestPKCE(unittest.TestCase):
    def test_verifier_and_s256_challenge(self):
        verifier = generate_code_verifier()
        challenge = generate_code_challenge(verifier)
        self.assertGreaterEqual(len(verifier), 43)
        self.assertLessEqual(len(verifier), 128)
        self.assertRegex(verifier, r"^[A-Za-z0-9_-]+$")
        self.assertRegex(challenge, r"^[A-Za-z0-9_-]{43}$")

    def test_rfc7636_vector(self):
        verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
        self.assertEqual(generate_code_challenge(verifier), "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM")

