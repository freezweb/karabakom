# SPDX-License-Identifier: Apache-2.0
"""Offline example: exercise the existing CLI with a synthetic HTTPS response."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import UUID

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SDK = ROOT / "libraries" / "karabakom-provider-python"
sys.path.insert(0, str(SDK / "src"))
from karabakom_provider import Client  # noqa: E402

ATTEMPT = "b1f84cb3-269a-4938-803b-03d324f080cc"
REGISTRATION = "b9ac7a6a-c41b-4c36-b7f2-3f2d32074824"
COMPOSITION = "a" * 64


class RegistrationExampleTest(unittest.TestCase):
    def test_cli_submits_original_document_and_saves_receipt(self):
        document = (HERE / "openapi.json").read_bytes()
        source = json.loads((HERE / "openapi-source.json").read_text(encoding="utf-8"))
        location = f"/api/v1/registrations/{REGISTRATION}"
        response = dict(registrationId=REGISTRATION, status="ADMITTED",
                        provider="synthetic-provider", composition=COMPOSITION,
                        digest=hashlib.sha256(document).hexdigest(),
                        received="2026-01-01T10:00:00Z", location=location)
        with tempfile.TemporaryDirectory() as directory, \
                patch("http.client.HTTPSConnection") as https, \
                patch.dict(os.environ, {"KB_ORIGIN": "https://registry.example",
                                       "KB_COMPOSITION": COMPOSITION, "KB_TOKEN": "fixture"}), \
                patch.dict(os.environ, {"KB_CA_FILE": ""}):
            # The SDK treats an empty CA path as a path, so remove the optional setting.
            os.environ.pop("KB_CA_FILE", None)
            connection = https.return_value
            reply = connection.getresponse.return_value
            reply.status, reply.length = 202, 0
            reply.headers.get_content_type.return_value = "application/json"
            reply.read.return_value = json.dumps(response).encode()
            reply.getheader.return_value = location
            receipt = Path(directory) / "registration.receipt"
            argv = [str(SDK / "example.py"), "openapi", str(HERE / "openapi.json"),
                    "machine-b-v1", str(receipt), "--source", str(HERE / "openapi-source.json"),
                    "--revision", "1", "--attempt", ATTEMPT]
            with patch.object(sys, "argv", argv):
                runpy.run_path(str(SDK / "example.py"), run_name="__main__")
            method, path, body, _ = connection.request.call_args.args
            self.assertEqual((method, path), ("POST", "/api/v1/registrations/openapi"))
            payload = json.loads(body)
            self.assertEqual(payload["source"], source)
            self.assertEqual(payload["attempt"], ATTEMPT)
            self.assertEqual(payload["key"], "machine-b-v1")
            self.assertEqual(base64.b64decode(payload["documentBase64"]), document)
            saved = json.loads(receipt.read_text(encoding="utf-8"))
            self.assertEqual(saved["registration_id"], REGISTRATION)
            self.assertEqual(saved["digest"], response["digest"])
            self.assertFalse(saved["replayed"])
            self.assertEqual(saved["status"], "ADMITTED")
            connection.close.assert_called_once()

    def test_invalid_source_is_rejected_before_transport(self):
        source = json.loads((HERE / "openapi-source.json").read_text(encoding="utf-8"))
        source["format"]["sourceType"] = "mcp"
        with patch("http.client.HTTPSConnection") as https:
            client = Client("https://registry.example", COMPOSITION, "fixture")
            with self.assertRaisesRegex(ValueError, "installed contract source"):
                client.technical("openapi", source, "machine-b-v1", UUID(ATTEMPT), "1",
                                 (HERE / "openapi.json").read_bytes())
            https.assert_not_called()

    def test_operation_describes_machine_identifier_and_celsius(self):
        spec = json.loads((HERE / "openapi.json").read_text(encoding="utf-8"))
        operation = spec["paths"]["/temperature/current"]["post"]
        request = operation["requestBody"]["content"]["application/json"]["schema"]
        response = operation["responses"]["200"]["content"]["application/json"]["schema"]
        pattern = request["properties"]["machineId"]["pattern"]
        self.assertIn("machineId", request["required"])
        self.assertIsNotNone(re.fullmatch(pattern, "Machine-B"))
        self.assertIsNone(re.fullmatch(pattern, "Line-B"))
        self.assertIn("temperatureCelsius", response["required"])
        self.assertEqual(response["properties"]["temperatureCelsius"]["type"], "number")


if __name__ == "__main__":
    unittest.main()
