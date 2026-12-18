
from src.validators import (
    normalize_digits,
    normalize_tax_id,
    normalize_iban,
    normalize_mobile
)

assert normalize_digits("١٢٣٤٥٦٧٨٩") == "123456789"

assert normalize_tax_id("123-456-789") == "123456789"

assert normalize_tax_id("123 456 789") == "123456789"

assert normalize_iban("eg81 0011 5306") == "EG8100115306"

assert normalize_mobile("+20 100 482 3391") == "01004823391"

assert normalize_mobile("0020 100 482 3391") == "01004823391"

print("Normalization tests passed!")



from src.validators import (
    validate_iban,
    get_iban_bank_code,
    validate_bank_name
)

valid_iban = "EG81 0011 5306 2601 8159 0830 1661 3"
invalid_iban = "EG90 0011 5306 2601 8159 0830 1661 3"

# IBAN tests
assert validate_iban(valid_iban) is True
assert validate_iban(invalid_iban) is False

# Format tests
assert validate_iban("EG810011") is False
assert validate_iban("GB810011530626018159083016613") is False

# Bank code tests
assert get_iban_bank_code(valid_iban) == "0011"

# Bank name tests
assert validate_bank_name(valid_iban, "Delta Commercial Bank") is True
assert validate_bank_name(valid_iban, "Cairo Trade Bank") is False

print("IBAN validation tests passed!")


from src.validators import (
    validate_tax_id,
    validate_cr_number,
    validate_cr_office,
    validate_mobile,
    validate_email,
    is_free_email,
    validate_category
)

# Tax ID
assert validate_tax_id("123456789") is True
assert validate_tax_id("123-456-789") is True
assert validate_tax_id("12345678") is False

# CR Number
assert validate_cr_number("1234") is True
assert validate_cr_number("123456") is True
assert validate_cr_number("123") is False
assert validate_cr_number("1234567") is False

# CR Office
assert validate_cr_office("Cairo") is True
assert validate_cr_office("Alexandria") is True
assert validate_cr_office("London") is False

# Mobile
assert validate_mobile("01004823391") is True
assert validate_mobile("+20 100 482 3391") is True
assert validate_mobile("01112345678") is True
assert validate_mobile("02012345678") is False

# Email
assert validate_email("supplier@gmail.com") is True
assert validate_email("supplier.company.com") is False
assert validate_email("@gmail.com") is False

# Free email warning
assert is_free_email("supplier@gmail.com") is True
assert is_free_email("supplier@company.com.eg") is False

# Category
assert validate_category("raw_materials") is True
assert validate_category("packaging") is True
assert validate_category("other") is False

print("R1-R7 validation tests passed!")



from src.validators import run_basic_validations

test_supplier = {
    "legal_name": "ABC Company",
    "tax_id": "12345678",
    "cr_number": "1234",
    "cr_office": "Cairo",
    "category": "raw_materials",
    "city": "Cairo",
    "governorate": "Cairo",
    "contact_name": "Ahmed",
    "contact_mobile": "01234567890",
    "contact_email": "abc@gmail.com",
    "bank_name": "Delta Commercial Bank",
    "iban": "EG81 0011 5306 2601 8159 0830 1661 3"
}

result = run_basic_validations(test_supplier)

assert "TAX_ID_INVALID" in result["reasons"]
assert "FREE_EMAIL_DOMAIN" in result["warnings"]
assert "IBAN_INVALID" not in result["reasons"]

print("Basic validation integration tests passed!")
