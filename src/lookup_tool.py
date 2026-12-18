
import csv
import re
from pathlib import Path
from difflib import SequenceMatcher

from src.validators import normalize_tax_id, normalize_iban


# Remove legal suffixes and common words according to project rules
REMOVED_NAME_WORDS = {
    "sae", "llc", "co", "company",
    "trading", "for", "el", "al", "and"
}


def normalize_vendor_name(name):
    if not name:
        return ""

    name = name.casefold()

    # Remove S.A.E. as one legal-form abbreviation
    name = re.sub(r"\bs\s*\.\s*a\s*\.\s*e\s*\.?", " ", name)

    # Replace punctuation and symbols with spaces
    name = re.sub(r"[^a-z0-9\s]", " ", name)

    words = name.split()
    words = [
        word for word in words
        if word not in REMOVED_NAME_WORDS
    ]

    return " ".join(words)


def names_match(name1, name2):
    normalized1 = normalize_vendor_name(name1)
    normalized2 = normalize_vendor_name(name2)

    if not normalized1 or not normalized2:
        return False

    if normalized1 == normalized2:
        return True

    similarity = SequenceMatcher(
        None,
        normalized1,
        normalized2
    ).ratio()

    return similarity >= 0.90


def load_vendors(csv_path=None):
    if csv_path is None:
        project_root = Path(__file__).resolve().parents[1]
        csv_path = project_root / "data" / "vendor_master.csv"

    with open(csv_path, mode="r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        return list(reader)


def lookup_vendor(supplier, csv_path=None):
    vendors = load_vendors(csv_path)

    supplier_tax_id = normalize_tax_id(
        supplier.get("tax_id", "")
    )

    supplier_iban = normalize_iban(
        supplier.get("iban", "")
    )

    supplier_name = supplier.get("legal_name", "")

    tax_id_matches = []
    iban_matches = []
    name_matches = []

    for vendor in vendors:
        vendor_tax_id = normalize_tax_id(
            vendor.get("tax_id", "")
        )

        vendor_iban = normalize_iban(
            vendor.get("iban", "")
        )

        # Search by Tax ID
        if supplier_tax_id and vendor_tax_id == supplier_tax_id:
            tax_id_matches.append(vendor)

        # Search by IBAN
        if supplier_iban and vendor_iban == supplier_iban:
            iban_matches.append(vendor)

        # Search by similar legal name
        if names_match(
            supplier_name,
            vendor.get("legal_name", "")
        ):
            name_matches.append(vendor)

    return {
        "tax_id_matches": [
            {
                "vendor_id": vendor["vendor_id"],
                "legal_name": vendor["legal_name"],
                "status": vendor["status"],
                "tax_id": vendor["tax_id"]
            }
            for vendor in tax_id_matches
        ],
        "iban_matches": [
            {
                "vendor_id": vendor["vendor_id"],
                "legal_name": vendor["legal_name"],
                "status": vendor["status"],
                "tax_id": vendor["tax_id"]
            } 
            for vendor in iban_matches
        ],
        "name_matches": [
            {
                "vendor_id": vendor["vendor_id"],
                "legal_name": vendor["legal_name"],
                "status": vendor["status"],
                "tax_id": vendor["tax_id"]
            }
            for vendor in name_matches
        ]
    }