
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
