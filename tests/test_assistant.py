import json
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.data import lookup
from app.routing import Intent, llm_route


class AssistantTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"BUSINESS_API_TOKEN": "test-secret", "ROUTER_MODE": "demo"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.client = TestClient(app)
        self.headers = {"Authorization": "Bearer test-secret"}

    def ask(self, question):
        return self.client.post("/ask", json={"question": question}, headers=self.headers)

    def test_health(self):
        self.assertEqual(self.client.get("/health").status_code, 200)

    def test_stock(self):
        response = self.ask("Сколько SKU-100 на складе?")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["stock"], 24)

    def test_debt(self):
        self.assertEqual(self.ask("Какова задолженность C-001?").json()["data"]["debt_rub"], 125000)

    def test_summary(self):
        self.assertEqual(self.ask("Сводка по бизнесу").json()["data"], {
            "total_units": 214, "total_debt_rub": 172500
        })

    def test_missing_record(self):
        self.assertEqual(self.ask("Остаток SKU-999").status_code, 404)

    def test_invalid_token(self):
        self.assertEqual(self.client.post("/ask", json={"question": "Сводка"}).status_code, 401)

    def test_no_configuration(self):
        with patch.dict(os.environ, {"BUSINESS_API_TOKEN": ""}):
            self.assertEqual(self.ask("Сводка").status_code, 503)

    def test_mutation_refused(self):
        self.assertEqual(self.ask("Удали остаток SKU-100").status_code, 422)

    def test_unsupported(self):
        self.assertEqual(self.ask("Покажи прогноз погоды").status_code, 422)

    def test_malformed_intent(self):
        with self.assertRaises(ValidationError):
            Intent(tool="stock", identifier="SKU-100' OR 1=1--")
        with self.assertRaises(ValidationError):
            Intent(tool="delete", identifier=None)

    def test_parameterized_lookup(self):
        with self.assertRaises(LookupError):
            lookup("stock", "SKU-100' OR 1=1--")

    def test_optional_llm_route_mock(self):
        class MockResponse:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return json.dumps({"choices": [{"message": {"content": '{"tool":"stock","identifier":"SKU-100"}'}}]}).encode()
        with patch.dict(os.environ, {"LLM_API_KEY": "mock", "LLM_MODEL": "mock-model"}):
            with patch("app.routing.urlopen", return_value=MockResponse()):
                self.assertEqual(llm_route("Покажи остаток").identifier, "SKU-100")

    def test_llm_error_returns_502(self):
        with patch("app.main.route", side_effect=RuntimeError("secret error")):
            response = self.ask("Сводка")
        self.assertEqual(response.status_code, 502)
        self.assertNotIn("secret error", response.text)


if __name__ == "__main__":
    unittest.main()
