
import json
import os
import time
import copy


from pathlib import Path
from threading import Lock
from datetime import datetime, timezone
from src.lookup_tool import lookup_vendor
from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import APIError

from src.schema import SupplierExtraction


# --------------------------------------------------
# Project paths and configuration
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]

load_dotenv(PROJECT_ROOT / ".env")

with open(PROJECT_ROOT / "config.json", "r", encoding="utf-8") as file:
    CONFIG = json.load(file)

GEMINI_CONFIG = CONFIG["gemini"]
PRICING_CONFIG = CONFIG["pricing"]

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError("GEMINI_API_KEY was not found in .env")


# --------------------------------------------------
# Gemini client
# --------------------------------------------------

client = genai.Client(
    api_key=API_KEY,
    http_options=types.HttpOptions(
        timeout=GEMINI_CONFIG["timeout_seconds"] * 1000
    )
)


# --------------------------------------------------
# Rate limiting
# --------------------------------------------------

_request_lock = Lock()
_last_request_time = 0.0


def wait_for_rate_limit():
    """Keep requests within the configured RPM limit."""

    global _last_request_time

    rpm = GEMINI_CONFIG["requests_per_minute"]
    minimum_interval = 60 / rpm

    with _request_lock:
        elapsed = time.monotonic() - _last_request_time
        wait_time = minimum_interval - elapsed

        if wait_time > 0:
            time.sleep(wait_time)

        _last_request_time = time.monotonic()


# --------------------------------------------------
# Prompt loading
# --------------------------------------------------

def load_prompt(version=None):
    """Load the requested prompt version."""

    if version is None:
        version = CONFIG["prompts"]["active_version"]

    prompt_path = CONFIG["prompts"]["versions"].get(version)

    if not prompt_path:
        raise ValueError(f"Unknown prompt version: {version}")

    full_path = PROJECT_ROOT / prompt_path

    return full_path.read_text(encoding="utf-8")


def get_gemini_response_schema():
    """
    Generate a Gemini-compatible JSON Schema.
    Remove unsupported fields and recursively resolve nested definitions.
    """
    schema = SupplierExtraction.model_json_schema()

    definitions = copy.deepcopy(schema.pop("$defs", {}))

    def resolve_refs(value):
        if isinstance(value, dict):
            if "$ref" in value:
                ref = value.pop("$ref")
                definition_name = ref.split("/")[-1]

                if definition_name not in definitions:
                    raise ValueError(f"Unknown schema reference: {ref}")

                definition = copy.deepcopy(definitions[definition_name])
                value.update(definition)

                # Resolve references inside the expanded definition.
                resolve_refs(value)
                return

            value.pop("additionalProperties", None)

            for nested_value in list(value.values()):
                resolve_refs(nested_value)

        elif isinstance(value, list):
            for item in value:
                resolve_refs(item)

    resolve_refs(schema)

    return schema



def get_lookup_tool():
    """
    Declare the vendor lookup function for Gemini.
    Python will execute this function when Gemini requests it.
    """

    return types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name="lookup_vendor",
                description=(
                    "Search the vendor master CSV for existing suppliers. "
                    "Search by tax ID, IBAN, and similar legal name. "
                    "Use the extracted supplier details. "
                    "Pass an empty string for any unavailable value."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "tax_id": types.Schema(
                            type=types.Type.STRING,
                            description="Supplier tax registration number."
                        ),
                        "iban": types.Schema(
                            type=types.Type.STRING,
                            description="Supplier bank IBAN."
                        ),
                        "legal_name": types.Schema(
                            type=types.Type.STRING,
                            description="Supplier full legal name."
                        )
                    },
                    required=[
                        "tax_id",
                        "iban",
                        "legal_name"
                    ]
                )
            )
        ]
    )




def execute_lookup_tool(function_call):
    """
    Execute Gemini's lookup_vendor function call in Python.
    """

    if function_call.name != "lookup_vendor":
        raise ValueError(
            f"Unknown function requested: {function_call.name}"
        )

    args = dict(function_call.args or {})

    supplier = {
        "tax_id": args.get("tax_id") or "",
        "iban": args.get("iban") or "",
        "legal_name": args.get("legal_name") or ""
    }

    return lookup_vendor(supplier)

# --------------------------------------------------
# Token usage and cost
# --------------------------------------------------

def calculate_cost(input_tokens, output_tokens):
    input_price = PRICING_CONFIG[
        "input_price_per_million_tokens"
    ]

    output_price = PRICING_CONFIG[
        "output_price_per_million_tokens"
    ]

    usd_to_egp = PRICING_CONFIG["usd_to_egp"]

    cost_usd = (
        input_tokens * input_price
        + output_tokens * output_price
    ) / 1_000_000

    return {
        "est_cost_usd": cost_usd,
        "est_cost_egp": cost_usd * usd_to_egp
    }


# --------------------------------------------------
# JSONL logging
# --------------------------------------------------

def log_llm_call(
    registration_id,
    step,
    model,
    input_tokens,
    output_tokens,
    thinking_tokens,
    latency_ms,
    attempt,
    status,
    cache_hit=False
):
    log_path = PROJECT_ROOT / "logs" / "llm_calls.jsonl"
    log_path.parent.mkdir(parents=True, exist_ok=True)

    cost = calculate_cost(input_tokens, output_tokens)

    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "registration_id": registration_id,
        "step": step,
        "model": model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "thinking_tokens": thinking_tokens,
        "latency_ms": latency_ms,
        "attempt": attempt,
        "status": status,
        "cache_hit": cache_hit,
        "est_cost_usd": cost["est_cost_usd"],
        "est_cost_egp": cost["est_cost_egp"]
    }

    with open(log_path, "a", encoding="utf-8") as file:
        file.write(json.dumps(record) + "\n")


# --------------------------------------------------
# Structured extraction
# --------------------------------------------------




def extract_supplier(
    source_text,
    registration_id,
    prompt_version=None
):
    """
    Extract supplier information using Gemini.

    Stage 1: Mandatory vendor lookup through function calling.
    Stage 2: Final structured extraction using Pydantic schema.

    Logs every Gemini API request separately.
    """

    if not source_text or not source_text.strip():
        raise ValueError("Source text cannot be empty")

    model = GEMINI_CONFIG["model"]
    prompt = load_prompt(prompt_version)

    full_prompt = (
        f"{prompt}\n\n"
        "SOURCE DOCUMENT:\n"
        f"{source_text}"
    )

    max_attempts = GEMINI_CONFIG["max_retries"]
    max_tool_rounds = GEMINI_CONFIG["max_tool_rounds"]
    max_requests = CONFIG["processing"]["max_requests_per_registration"]

    request_count = 0
    total_attempts = 0

    total_input_tokens = 0
    total_output_tokens = 0
    total_thinking_tokens = 0

    start_time = time.monotonic()

    def send_request(contents, config, step):

        nonlocal request_count
        nonlocal total_attempts
        nonlocal total_input_tokens
        nonlocal total_output_tokens
        nonlocal total_thinking_tokens

        for attempt in range(1, max_attempts + 1):

            if request_count >= max_requests:
                raise RuntimeError(
                    "Maximum Gemini requests per registration exceeded"
                )

            wait_for_rate_limit()

            request_count += 1
            total_attempts += 1

            request_start = time.monotonic()

            try:

                response = client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=config
                )

            except Exception as api_error:

                latency_ms = int(
                    (time.monotonic() - request_start) * 1000
                )

                status_code = (
                    getattr(api_error, "code", None)
                    or getattr(api_error, "status_code", None)
                )

                log_llm_call(
                    registration_id=registration_id,
                    step=step,
                    model=model,
                    input_tokens=0,
                    output_tokens=0,
                    thinking_tokens=0,
                    latency_ms=latency_ms,
                    attempt=attempt,
                    status=f"error_{status_code or 'unknown'}"
                )

                retryable = (
                    status_code == 429
                    or status_code in (500, 502, 503, 504)
                )

                if not retryable or attempt == max_attempts:
                    raise

                time.sleep(2 ** attempt)
                continue

            latency_ms = int(
                (time.monotonic() - request_start) * 1000
            )

            input_tokens = 0
            output_tokens = 0
            thinking_tokens = 0

            usage_metadata = getattr(
                response,
                "usage_metadata",
                None
            )

            if usage_metadata:

                input_tokens = (
                    usage_metadata.prompt_token_count or 0
                )

                thinking_tokens = (
                    usage_metadata.thoughts_token_count or 0
                )

                candidate_tokens = (
                    usage_metadata.candidates_token_count or 0
                )

                output_tokens = (
                    candidate_tokens + thinking_tokens
                )

            total_input_tokens += input_tokens
            total_output_tokens += output_tokens
            total_thinking_tokens += thinking_tokens

            log_llm_call(
                registration_id=registration_id,
                step=step,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                thinking_tokens=thinking_tokens,
                latency_ms=latency_ms,
                attempt=attempt,
                status="success"
            )

            return response

        raise RuntimeError("Gemini request failed after retries")

    try:

        # ------------------------------------------
        # STAGE 1: Mandatory vendor lookup
        # ------------------------------------------

        lookup_config = types.GenerateContentConfig(
            temperature=0.1,
            tools=[get_lookup_tool()],
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(
                    mode="ANY",
                    allowed_function_names=["lookup_vendor"]
                )
            )
        )

        lookup_response = send_request(
            contents=[full_prompt],
            config=lookup_config,
            step="vendor_lookup"
        )

        function_calls = (
            getattr(lookup_response, "function_calls", None) or []
        )


        if not function_calls:
            raise RuntimeError(
                "Gemini did not call the required lookup_vendor function"
            )

        if max_tool_rounds < 1:
            raise RuntimeError("Tool calling is disabled by configuration")

        tool_rounds = 1
        lookup_results = {
            "tax_id_matches": [],
            "iban_matches": [],
            "name_matches": []
        }
        contents = [
            full_prompt,
            lookup_response.candidates[0].content
        ]

        for function_call in function_calls:


            tool_result = execute_lookup_tool(function_call)
            for key in lookup_results:
                lookup_results[key].extend(tool_result.get(key, []))
            function_response = types.Part.from_function_response(
                name=function_call.name,
                response=tool_result
            )

            contents.append(
                types.Content(
                    role="user",
                    parts=[function_response]
                )
            )
        contents.append(
            types.Content(
                role="user",
                parts=[
                    types.Part.from_text(
                        text=(
                                "The vendor lookup has been executed successfully. "
                                "Use the lookup results provided above. "
                                "Now complete the supplier extraction and return "
                                "the final structured JSON only. "
                                "Do not request or call any additional tools."
                        )
                    )
                ]
            )
        )
        # ------------------------------------------
        # STAGE 2: Final structured extraction
        # ------------------------------------------

        extraction_config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=get_gemini_response_schema(),
            temperature=0.1
        )

        extraction_response = send_request(
            contents=contents,
            config=extraction_config,
            step="extraction"
        )

        parsed_data = extraction_response.parsed

        if parsed_data is None:
            parsed_data = SupplierExtraction.model_validate_json(
                extraction_response.text
            )

        total_latency_ms = int(
            (time.monotonic() - start_time) * 1000
        )

        return {
            "data": parsed_data,
            "lookup_results": lookup_results,
            "usage": {
                "input_tokens": total_input_tokens,
                "output_tokens": total_output_tokens,
                "thinking_tokens": total_thinking_tokens
            },
            "attempts": total_attempts,
            "tool_rounds": tool_rounds,
            "requests": request_count,
            "latency_ms": total_latency_ms
        }

    except Exception:
        raise
