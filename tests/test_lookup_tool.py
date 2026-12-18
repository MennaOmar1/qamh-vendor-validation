
from src.lookup_tool import (
    load_vendors,
    normalize_vendor_name,
    names_match,
    lookup_vendor
)

# Test loading CSV
vendors = load_vendors()

assert len(vendors) > 0
assert "vendor_id" in vendors[0]
assert "tax_id" in vendors[0]
assert "iban" in vendors[0]

# Test name normalization
assert normalize_vendor_name("Saad Plastics S.A.E.") == "saad plastics"

# Test name similarity
assert names_match(
    "Saad Plastics S.A.E.",
    "Saad Plastics"
)

# Test lookup using an existing vendor
supplier = {
    "legal_name": vendors[0]["legal_name"],
    "tax_id": vendors[0]["tax_id"],
    "iban": vendors[0]["iban"]
}

result = lookup_vendor(supplier)

assert len(result["tax_id_matches"]) >= 1
assert len(result["iban_matches"]) >= 1

print("Vendor lookup tests passed!")
print("Total vendors loaded:", len(vendors))
print("Tax ID matches:", len(result["tax_id_matches"]))
print("IBAN matches:", len(result["iban_matches"]))
print("Name matches:", len(result["name_matches"]))

import csv
import tempfile
from pathlib import Path

assert normalize_vendor_name("Saad Plastics S.A.E.") == "saad plastics"
assert normalize_vendor_name("Ragab Trading Company") == "ragab"

# Test that lookup returns ALL duplicate matches
test_vendors = [
    {
        "vendor_id": "V-TEST-01",
        "legal_name": "Test Company",
        "tax_id": "123456789",
        "iban": "EG810011530626018159083016613",
        "status": "active"
    },
    {
        "vendor_id": "V-TEST-02",
        "legal_name": "Test Company",
        "tax_id": "123456789",
        "iban": "EG810011530626018159083016613",
        "status": "inactive"
    }
]

with tempfile.TemporaryDirectory() as temp_dir:
    test_csv = Path(temp_dir) / "vendors.csv"

    with open(test_csv, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=test_vendors[0].keys())
        writer.writeheader()
        writer.writerows(test_vendors)

    result = lookup_vendor({
        "legal_name": "Test Company",
        "tax_id": "123456789",
        "iban": "EG810011530626018159083016613"
    }, csv_path=test_csv)

    assert len(result["tax_id_matches"]) == 2
    assert len(result["iban_matches"]) == 2
    assert len(result["name_matches"]) == 2

print("Name normalization tests passed!")
print("Duplicate lookup tests passed!")