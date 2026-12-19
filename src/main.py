import json
import csv
import hashlib

from pathlib import Path
from datetime import datetime, timezone

from src.llm_client import extract_supplier, calculate_cost
from src.validators import (
    run_basic_validations,
    normalize_tax_id,
    normalize_iban,
    normalize_mobile,
)
from src.decide import decide_supplier
from src.schema import SupplierExtraction


BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data"
REGISTRATIONS_DIR = DATA_DIR / "registrations"
VENDOR_MASTER_PATH = DATA_DIR / "vendor_master.csv"

OUT_DIR = BASE_DIR / "out"
APPROVED_DIR = OUT_DIR / "approved"
REJECTED_DIR = OUT_DIR / "rejected"
ERRORS_DIR = OUT_DIR / "errors"
CACHE_DIR = OUT_DIR / "cache"

LOGS_DIR = BASE_DIR / "logs"

for directory in [
    APPROVED_DIR,
    REJECTED_DIR,
    ERRORS_DIR,
    CACHE_DIR,
    LOGS_DIR,
]:
    directory.mkdir(parents=True, exist_ok=True)


CONFIG_PATH = BASE_DIR / "config.json"


def load_config():
    with CONFIG_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


CONFIG = load_config()

ACTIVE_PROMPT_VERSION = CONFIG["prompts"]["active_version"]
MODEL_NAME = CONFIG["gemini"]["model"]
CACHE_ENABLED = CONFIG["processing"]["cache_enabled"]
MAX_REGISTRATIONS = CONFIG["processing"]["max_registrations"]


def get_registration_files():
    """
    Return registration files sorted by filename.
    """
    files = [
        file
        for file in REGISTRATIONS_DIR.iterdir()
        if file.is_file() and file.suffix.lower() in {".txt", ".json"}
    ]

    return sorted(files, key=lambda file: file.name)

def read_registration_file(file_path):
    """
    Read a registration file and return its content as text.
    Supports TXT and JSON files.
    """
    return file_path.read_text(encoding="utf-8")

def get_registration_id(file_path):
    """
    Extract registration ID from filename.
    """
    return file_path.stem

def generate_cache_key(content, prompt_version):
    """
    Generate a unique cache key based on file content and prompt version.
    """
    cache_content = f"{prompt_version}:{content}"

    return hashlib.sha256(
        cache_content.encode("utf-8")
    ).hexdigest()


def load_from_cache(cache_key):
    """
    Load cached extraction result if it exists.
    """
    cache_file = CACHE_DIR / f"{cache_key}.json"

    if not cache_file.exists():
        return None

    with cache_file.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_to_cache(cache_key, result):
    """
    Save extraction result to cache.
    """
    cache_file = CACHE_DIR / f"{cache_key}.json"

    with cache_file.open("w", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=4)



def convert_supplier_to_dict(supplier):
    """
    Convert Pydantic supplier model to dictionary.
    """
    if isinstance(supplier, SupplierExtraction):
        return supplier.model_dump()

    return supplier

def normalize_supplier_output(supplier):
    """
    Normalize supplier fields before saving the final output.
    """
    supplier = supplier.copy()

    supplier["tax_id"] = normalize_tax_id(
        supplier.get("tax_id") or ""
    )

    supplier["iban"] = normalize_iban(
        supplier.get("iban") or ""
    )

    mobile = normalize_mobile(
        supplier.get("contact_mobile") or ""
    )

    if mobile.startswith("0"):
        mobile = "+20" + mobile[1:]

    supplier["contact_mobile"] = mobile

    return supplier


def save_registration_result(result):
    """
    Save registration result in the appropriate output directory.
    """
    decision = result["decision"].lower()

    output_directories = {
        "approved": APPROVED_DIR,
        "rejected": REJECTED_DIR,
        "error": ERRORS_DIR,
    }

    output_dir = output_directories.get(decision)

    if output_dir is None:
        raise ValueError(f"Unknown decision: {decision}")

    registration_id = result["registration_id"]
    output_file = output_dir / f"{registration_id}.json"

    with output_file.open("w", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=4)

    return output_file

def create_summary_row(
    registration_id,
    source_file,
    decision,
    reasons,
    warnings,
    matches,
    usage=None,
    requests=0,
):
    """
    Build one row for the run summary CSV.
    """
    usage = usage or {}

    input_tokens = usage.get("input_tokens", 0)
    output_tokens = usage.get("output_tokens", 0)

    cost = calculate_cost(input_tokens, output_tokens)

    return {
        "registration_id": registration_id,
        "source_file": source_file,
        "decision": decision,
        "reasons": "; ".join(reasons),
        "warnings": "; ".join(warnings),
        "matches": json.dumps(matches, ensure_ascii=False),
        "requests": requests,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "est_cost_usd": cost["est_cost_usd"],
        "est_cost_egp": cost["est_cost_egp"],
    }


def write_summary_csv(rows):
    """
    Write all registration summary rows to CSV.
    """
    summary_file = OUT_DIR / "run_summary.csv"

    fieldnames = [
        "registration_id",
        "source_file",
        "decision",
        "reasons",
        "warnings",
        "matches",
        "requests",
        "input_tokens",
        "output_tokens",
        "est_cost_usd",
        "est_cost_egp",
    ]

    with summary_file.open(
        "w",
        encoding="utf-8",
        newline=""
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(rows)

    return summary_file


def process_registration(file_path, previously_approved):
    """
    Process one supplier registration from extraction to final decision.
    Supports both cache hits and fresh Gemini extraction.
    """

    # 1. Read registration file
    registration_id = get_registration_id(file_path)
    source_text = read_registration_file(file_path)

    # 2. Generate cache key
    cache_key = generate_cache_key(
        source_text,
        ACTIVE_PROMPT_VERSION
    )

    # 3. Check cache
    cached_result = None

    if CACHE_ENABLED:
        cached_result = load_from_cache(cache_key)

    if cached_result is not None:
        print(f"[CACHE HIT] {registration_id}")

        extraction_result = cached_result
        cache_hit = True

    else:
        print(f"[CACHE MISS] {registration_id}")

        # Call Gemini
        extraction_result = extract_supplier(
            source_text=source_text,
            registration_id=registration_id,
            prompt_version=ACTIVE_PROMPT_VERSION
        )

        # Convert Pydantic model to dictionary
        extraction_result["data"] = convert_supplier_to_dict(
            extraction_result["data"]
        )

        # Save extraction result in cache
        if CACHE_ENABLED:
            save_to_cache(cache_key, extraction_result)

        cache_hit = False

    # 4. Get usage information
    usage = extraction_result.get("usage", {})
    requests = extraction_result.get("requests", 0)

    if cache_hit:
        usage = {
            "input_tokens": 0,
            "output_tokens": 0,
            "thinking_tokens": 0,
        }
        requests = 0

    # 5. Prepare supplier data
    supplier = convert_supplier_to_dict(
        extraction_result["data"]
    )

    supplier = normalize_supplier_output(supplier)

    # 6. Get vendor lookup results from Gemini tool calling
    lookup_results = extraction_result.get(
        "lookup_results",
        {
            "tax_id_matches": [],
            "iban_matches": [],
            "name_matches": [],
        }
    )

    # 7. Run basic validations (R1-R7)
    validation_result = run_basic_validations(supplier)

    print(f"[VALIDATION] {registration_id}")
    print("Reasons:", validation_result["reasons"])
    print("Warnings:", validation_result["warnings"])

    # 8. Run decision engine (R8-R11)
    decision_result = decide_supplier(
        supplier=supplier,
        lookup_results=lookup_results,
        previously_approved=previously_approved,
        initial_reasons=validation_result["reasons"],
        initial_warnings=validation_result["warnings"],
    )

    decision = decision_result["decision"]
    reasons = decision_result["reasons"]
    warnings = decision_result["warnings"]
    matches = decision_result["matches"]

    print(f"[DECISION] {registration_id}: {decision}")

    # 9. Prepare final output
    output_result = {
        "registration_id": registration_id,
        "source_file": file_path.name,
        "decision": decision,
        "reasons": reasons,
        "warnings": warnings,
        "matches": matches,
        "supplier": supplier,
        "prompt_version": ACTIVE_PROMPT_VERSION,
        "model": MODEL_NAME,
        "processed_at": datetime.now(timezone.utc).isoformat(),
    }

    # 10. Save final result
    saved_path = save_registration_result(output_result)

    print(f"[SAVED] {saved_path}")

    # Return summary metadata for the main pipeline.
    # These internal fields are NOT included in the saved JSON.
    output_result["_usage"] = usage
    output_result["_requests"] = requests
    output_result["_cache_hit"] = cache_hit

    return output_result




def run_pipeline():
    """
    Process all registration files and generate the run summary.
    """

    registration_files = get_registration_files()
    registration_files = registration_files[:MAX_REGISTRATIONS]


    previously_approved = {}
    summary_rows = []

    print("=" * 60)
    print("QAMH VENDOR VALIDATION")
    print(f"Registrations to process: {len(registration_files)}")
    print("=" * 60)

    for file_path in registration_files:

        registration_id = get_registration_id(file_path)

        print("\n" + "-" * 60)
        print(f"Processing: {registration_id}")
        print("-" * 60)

        try:
            result = process_registration(
                file_path=file_path,
                previously_approved=previously_approved
            )

            usage = result.get("_usage", {})
            requests = result.get("_requests", 0)

        except Exception as error:

            print(f"[ERROR] {registration_id}: {error}")

            error_result = {
                "registration_id": registration_id,
                "source_file": file_path.name,
                "decision": "error",
                "error": str(error),
                "processed_at": datetime.now(timezone.utc).isoformat(),
            }

            save_registration_result(error_result)

            result = error_result

            usage = {
                "input_tokens": 0,
                "output_tokens": 0,
                "thinking_tokens": 0,
            }

            requests = 0

        # Add result to the run summary
        summary_row = create_summary_row(
            registration_id=registration_id,
            source_file=file_path.name,
            decision=result["decision"],
            reasons=result.get("reasons", []),
            warnings=result.get("warnings", []),
            matches=result.get("matches", []),
            usage=usage,
            requests=requests,
        )

        summary_rows.append(summary_row)

        # Track approved suppliers for R10
        if result["decision"] == "approved":

            tax_id = normalize_tax_id(
                result["supplier"].get("tax_id") or ""
            )

            if tax_id:
                previously_approved[tax_id] = registration_id

    # Generate CSV summary
    summary_path = write_summary_csv(summary_rows)

    print("\n" + "=" * 60)
    print("PROCESSING COMPLETED")
    print(f"Total registrations: {len(summary_rows)}")
    print(f"Summary saved to: {summary_path}")
    print("=" * 60)

    return summary_rows

if __name__ == "__main__":
    run_pipeline()
