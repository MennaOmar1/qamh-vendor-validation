
from src.validators import normalize_tax_id, normalize_iban


def add_unique(items, value):
    """Add a value only if it does not already exist."""
    if value not in items:
        items.append(value)


def decide_supplier(
    supplier,
    lookup_results,
    previously_approved=None,
    initial_reasons=None,
    initial_warnings=None
):
    """
    Apply business decision rules R8-R11.

    supplier:
        Extracted supplier information.

    lookup_results:
        Results returned by lookup_vendor().

    previously_approved:
        Previously approved tax IDs in the current batch.
        Can be a set or a dictionary: tax_id -> registration_id.

    initial_reasons / initial_warnings:
        Results from R1-R7 validation.
    """

    reasons = list(initial_reasons or [])
    warnings = list(initial_warnings or [])
    matches = []

    previously_approved = previously_approved or {}

    tax_id = normalize_tax_id(supplier.get("tax_id", ""))
    iban = normalize_iban(supplier.get("iban", ""))

    # --------------------------------------------------
    # R8: Unresolved conflicting data
    # --------------------------------------------------

    conflicts = supplier.get("conflicts") or []

    for conflict in conflicts:
        if isinstance(conflict, dict):
            field = conflict.get("field", "unknown")
        else:
            field = "unknown"

        add_unique(reasons, f"INCONSISTENT_DATA:{field}")

    # --------------------------------------------------
    # R9a, R9b, R9c: Existing tax ID matches
    # --------------------------------------------------

    tax_matches = lookup_results.get("tax_id_matches", [])

    for vendor in tax_matches:
        status = vendor.get("status", "").strip().lower()

        if status == "active":
            rule = "R9a"
            reason = "DUPLICATE_TAX_ID"

        elif status == "inactive":
            rule = "R9b"
            reason = "REACTIVATE_EXISTING"

        elif status == "blocked":
            rule = "R9c"
            reason = "VENDOR_BLOCKED"

        else:
            continue

        add_unique(reasons, reason)

        matches.append({
            "rule": rule,
            "vendor_id": vendor["vendor_id"],
            "status": status
        })

    # --------------------------------------------------
    # R9d: Same IBAN with a different tax ID
    # --------------------------------------------------

    iban_matches = lookup_results.get("iban_matches", [])

    for vendor in iban_matches:
        vendor_tax_id = normalize_tax_id(vendor.get("tax_id", ""))

        if vendor_tax_id and vendor_tax_id != tax_id:
            add_unique(reasons, "DUPLICATE_IBAN")

            matches.append({
                "rule": "R9d",
                "vendor_id": vendor["vendor_id"],
                "status": vendor.get("status", "")
            })

    # --------------------------------------------------
    # R9e: Possible duplicate company name
    # --------------------------------------------------

    name_matches = lookup_results.get("name_matches", [])

    for vendor in name_matches:
        vendor_tax_id = normalize_tax_id(vendor.get("tax_id", ""))

        if vendor_tax_id and vendor_tax_id != tax_id:
            add_unique(warnings, "POSSIBLE_DUPLICATE_NAME")

            matches.append({
                "rule": "R9e",
                "vendor_id": vendor["vendor_id"],
                "status": vendor.get("status", "")
            })

    # --------------------------------------------------
    # R10: Duplicate registration in the same batch
    # --------------------------------------------------

    if tax_id:
        if isinstance(previously_approved, dict):
            previous_registration_id = previously_approved.get(tax_id)
        else:
            previous_registration_id = (
                "previously_approved"
                if tax_id in previously_approved
                else None
            )

        if previous_registration_id:
            add_unique(reasons, "DUPLICATE_IN_BATCH")

            matches.append({
                "rule": "R10",
                "registration_id": previous_registration_id
            })

    # --------------------------------------------------
    # R11: Suspicious instructions
    # --------------------------------------------------

    suspicious_instructions = supplier.get("suspicious_instructions") or []

    if suspicious_instructions:
        add_unique(warnings, "SUSPICIOUS_INSTRUCTION")

    # --------------------------------------------------
    # Final decision
    # --------------------------------------------------

    decision = "rejected" if reasons else "approved"

    return {
        "decision": decision,
        "reasons": reasons,
        "warnings": warnings,
        "matches": matches
    }
