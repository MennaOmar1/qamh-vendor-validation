# Qamh Vendor Validation

An AI-assisted supplier registration validation system built with
Python, Google Gemini, Pydantic, and deterministic business rules.

## Project Overview

Qamh Vendor Validation automates the validation of supplier registration
documents in TXT and JSON formats.

The system uses Google Gemini to extract structured supplier
information, then validates the extracted data using Python business
rules and checks existing suppliers against a vendor master CSV file.

The LLM is responsible for data extraction and vendor lookup tool
requests. Final approval and rejection decisions are made by
deterministic Python logic.

## Key Features

- Supports TXT and JSON registration documents.
- Structured extraction using Google Gemini.
- Pydantic schema validation.
- Gemini function calling for vendor lookup.
- Supplier validation against a vendor master CSV.
- Tax ID, commercial registration, IBAN, bank, mobile, and emailchecks.
- Duplicate supplier detection.
- Batch-level duplicate detection.
- Suspicious instruction detection.
- Retry handling for temporary API errors.
- Content-based caching with prompt versioning.
- API usage, token, latency, and estimated cost logging.
- JSON output files and CSV run summary.

## Technology Stack

- Python 3.12
- Google Gemini API (`google-genai`)
- Pydantic
- python-dotenv
- CSV and JSON
- unittest

## Project Structure

```text
qamh-vendor-validation/
├── config.json
├── requirements.txt
├── .env.example
├── README.md
├── data/
│   ├── registrations/
│   ├── vendor_master.csv
│   └── validation_rules.md
├── prompts/
│   ├── extract_v1.txt
│   └── extract_v2.txt
├── src/
│   ├── main.py
│   ├── llm_client.py
│   ├── schema.py
│   ├── validators.py
│   ├── lookup_tool.py
│   └── decide.py
├── tests/
│   ├── test_validators.py
│   ├── test_lookup_tool.py
│   ├── test_decide.py
│   └── test_retries.py
├── out/
│   ├── approved/
│   ├── rejected/
│   ├── errors/
│   ├── cache/
│   └── run_summary.csv
├── logs/
│   └── llm_calls.jsonl
└── docs/
    └── results.md
```

## Setup and Installation

### 1. Clone the repository

```bash
git clone https://github.com/MennaOmar1/qamh-vendor-validation.git
cd qamh-vendor-validation
```

### 2. Create and activate a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure the Gemini API key

Create a `.env` file in the project root:

```env
GEMINI_API_KEY=your_api_key_here
```

Never commit your `.env` file or expose your API key.

### 5. Run the pipeline

```bash
python -m src.main
```

## Running Tests

Run the test modules individually:

```bash
python -m tests.test_validators
python -m tests.test_lookup_tool
python -m tests.test_decide
python -m tests.test_retries
```

Compile the source files:

```bash
python -m py_compile src/*.py
```

## Output Files

The pipeline generates:

---

Location Description

---

`out/approved/` Approved supplier registrations

`out/rejected/` Rejected supplier registrations

`out/errors/` Registrations that encountered
processing errors

`out/cache/` Cached extraction results

`out/run_summary.csv` Batch decisions, API usage, tokens,
and estimated costs

`logs/llm_calls.jsonl` Detailed API call logs
-----------------------------------------------------------------------

## Decision Logic

The validation process is divided into two main stages:

1. **Extraction:** Gemini extracts supplier information into a
   structured Pydantic-compatible format and can request vendor lookup
   through function calling.
2. **Validation and decision:** Python normalizes extracted values,
   applies validation rules, checks vendor matches, and determines the
   final decision.

The LLM does not independently approve or reject suppliers.

## Results

The final test batch processed 20 registrations:

Result Count

---

Approved 6
Rejected 14
Errors 0

The final batch used 34 API requests, with estimated costs of
approximately \$0.03045 USD.

For detailed results, validation outcomes, and API usage, see
[`docs/results.md`](docs/results.md).

## Configuration

Project settings are stored in `config.json`, including:

- Gemini model and timeout.
- Retry and request limits.
- Prompt versions.
- Token pricing assumptions.
- Cache settings.
- Maximum registrations per run.

## Security Notes

- API credentials are stored in environment variables.
- `.env` must not be committed.
- Registration documents are treated as untrusted input.
- Embedded instructions in supplier documents must not override system
  instructions or validation rules.

## Limitations

- The vendor master is a CSV-based reference dataset.
- Cost values are estimates based on configured pricing assumptions.
- The system is a validation prototype and does not write to an
  external vendor management system.
