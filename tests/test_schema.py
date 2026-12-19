
from pydantic import ValidationError

from src.schema import SupplierExtraction, FieldConflict


# Test 1: Valid supplier data
supplier = SupplierExtraction(
    legal_name="Saad Plastics S.A.E.",
    tax_id="712331211",
    cr_number="10997",
    cr_office="Fayoum",
    category="packaging",
    city="Fayoum",
    governorate="Fayoum",
    contact_name="Marwa Kamel",
    contact_mobile="01509490323",
    contact_email="marwa@example.com",
    bank_name="Delta Commercial Bank",
    iban="EG810011530626018159083016613"
)

assert supplier.legal_name == "Saad Plastics S.A.E."
assert supplier.category == "packaging"
assert supplier.conflicts == []
assert supplier.suspicious_instructions == []


# Test 2: Missing fields are allowed during extraction
incomplete_supplier = SupplierExtraction(
    legal_name="Test Company"
)

assert incomplete_supplier.tax_id is None
assert incomplete_supplier.iban is None


# Test 3: Conflict structure
conflict = FieldConflict(
    field="contact_mobile",
    values=["01012345678", "01112345678"]
)

assert len(conflict.values) == 2


# Test 4: Invalid category must be rejected
try:
    SupplierExtraction(
        legal_name="Test Company",
        category="food"
    )
    raise AssertionError("Invalid category was accepted!")

except ValidationError:
    pass


# Test 5: Extra fields must be rejected
try:
    SupplierExtraction(
        legal_name="Test Company",
        unknown_field="unexpected"
    )
    raise AssertionError("Unknown field was accepted!")

except ValidationError:
    pass


print("Schema tests passed!")
print("All supplier fields validated successfully!")
