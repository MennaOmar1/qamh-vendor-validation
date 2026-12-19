
import unittest
from types import SimpleNamespace
from unittest.mock import patch, call

from src import llm_client
from src.schema import SupplierExtraction
from google.genai.errors import APIError


def make_api_error(code):
    return APIError(
        code=code,
        response_json={
            "error": {
                "code": code,
                "message": "Simulated API error"
            }
        }
    )


def make_lookup_response():
    """Simulate Gemini requesting the vendor lookup tool."""

    function_call = SimpleNamespace(
        name="lookup_vendor",
        args={
            "tax_id": "318402557",
            "iban": "EG170011026367317787781142803",
            "legal_name": "El Nour Bakery Ingredients S.A.E."
        }
    )

    return SimpleNamespace(
        function_calls=[function_call],
        candidates=[
            SimpleNamespace(content="fake assistant content")
        ],
        usage_metadata=SimpleNamespace(
            prompt_token_count=100,
            candidates_token_count=50,
            thoughts_token_count=10
        ),
        text=""
    )


def make_extraction_response():
    """Simulate Gemini returning structured supplier data."""

    return SimpleNamespace(
        parsed=SupplierExtraction.model_construct(),
        usage_metadata=SimpleNamespace(
            prompt_token_count=100,
            candidates_token_count=50,
            thoughts_token_count=10
        ),
        text="{}"
    )


class RetryTests(unittest.TestCase):

    @patch("src.llm_client.execute_lookup_tool")
    @patch("src.llm_client.time.sleep")
    @patch("src.llm_client.log_llm_call")
    @patch("src.llm_client.wait_for_rate_limit")
    @patch("src.llm_client.client.models.generate_content")
    def test_retry_then_success(
        self,
        mock_generate,
        mock_rate_limit,
        mock_log,
        mock_sleep,
        mock_execute_lookup
    ):
        """Retry a temporary error, then complete both stages."""

        mock_generate.side_effect = [
            make_api_error(503),
            make_lookup_response(),
            make_extraction_response()
        ]

        mock_execute_lookup.return_value = {
            "tax_id_matches": [
                {
                    "vendor_id": "V-10001",
                    "legal_name": "Existing Supplier",
                    "status": "active",
                    "tax_id": "318402557"
                }
            ],
            "iban_matches": [],
            "name_matches": []
        }

        result = llm_client.extract_supplier(
            source_text="Test supplier registration",
            registration_id="TEST-RETRY"
        )

        self.assertEqual(result["attempts"], 3)
        self.assertEqual(result["requests"], 3)
        self.assertEqual(result["tool_rounds"], 1)

        self.assertEqual(mock_generate.call_count, 3)

        self.assertEqual(
            mock_sleep.call_args_list,
            [call(2)]
        )

        self.assertEqual(
            result["usage"]["input_tokens"],
            200
        )

        self.assertEqual(
            result["usage"]["output_tokens"],
            120
        )

        self.assertEqual(
            mock_execute_lookup.call_count,
            1
        )
        self.assertEqual(
            len(result["lookup_results"]["tax_id_matches"]),
            1
        )

        self.assertEqual(
            result["lookup_results"]["tax_id_matches"][0]["vendor_id"],
            "V-10001"
        )
        self.assertEqual(mock_log.call_count, 3)

        print("Retry then success test passed!")

    @patch("src.llm_client.execute_lookup_tool")
    @patch("src.llm_client.time.sleep")
    @patch("src.llm_client.log_llm_call")
    @patch("src.llm_client.wait_for_rate_limit")
    @patch("src.llm_client.client.models.generate_content")
    def test_no_retry_on_400(
        self,
        mock_generate,
        mock_rate_limit,
        mock_log,
        mock_sleep,
        mock_execute_lookup
    ):
        """A 400 error should stop immediately."""

        mock_generate.side_effect = make_api_error(400)

        with self.assertRaises(APIError):
            llm_client.extract_supplier(
                source_text="Test supplier registration",
                registration_id="TEST-400"
            )

        self.assertEqual(mock_generate.call_count, 1)
        mock_sleep.assert_not_called()

        self.assertEqual(mock_log.call_count, 1)

        print("No retry on 400 test passed!")


if __name__ == "__main__":
    unittest.main()
