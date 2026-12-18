
import re
import string


# Commercial registry offices from validation_rules.md
REGISTRY_OFFICES = {
    "cairo", "giza", "alexandria", "10th of ramadan",
    "6th of october", "obour", "sadat city", "badr city",
    "mansoura", "tanta", "zagazig", "ismailia",
    "port said", "suez", "damietta", "fayoum",
    "beni suef", "minya", "assiut", "sohag",
    "kafr el sheikh"
}

# Bank codes from validation_rules.md
BANK_CODES = {
    "0011": "Delta Commercial Bank",
    "0023": "Nile Capital Bank",
    "0037": "Cairo Trade Bank",
    "0042": "Suez Union Bank",
    "0056": "Alexandria Gulf Bank",
    "0068": "Misr Heritage Bank"
}

FREE_EMAIL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "hotmail.com",
    "outlook.com"
}


def normalize_digits(value):
    """Convert Arabic-Indic digits into English digits."""
    if not isinstance(value, str):
        return value

    translation = str.maketrans(
        "٠١٢٣٤٥٦٧٨٩",
        "0123456789"
    )
    return value.translate(translation)


def normalize_tax_id(value):
    """Remove spaces and dashes from tax ID."""
    if not value:
        return ""

    value = normalize_digits(value)
    return re.sub(r"[\s-]", "", value)


def normalize_iban(value):
    if not value:
        return ""

    value = normalize_digits(value)
    return re.sub(r"\s+", "", value).upper()


def normalize_mobile(value):
    """Normalize Egyptian mobile number."""
    if not value:
        return ""

    value = normalize_digits(value)
    value = re.sub(r"[\s-]", "", value)

    if value.startswith("+20"):
        value = "0" + value[3:]

    elif value.startswith("0020"):
        value = "0" + value[4:]

    return value


def iban_mod97(iban):
    """
    Calculate the IBAN checksum using Mod 97.
    Returns the remainder.
    """
    rearranged = iban[4:] + iban[:4]

    numeric_string = ""

    for char in rearranged:
        if char.isdigit():
            numeric_string += char
        elif char.isalpha():
            numeric_string += str(ord(char.upper()) - 55)
        else:
            return None

    # Calculate remainder without converting
    # the entire string into a huge integer.
    remainder = 0

    for digit in numeric_string:
        remainder = (remainder * 10 + int(digit)) % 97

    return remainder


def validate_iban(iban):
    """
    Validate Egyptian IBAN format and checksum.
    Returns True if valid, otherwise False.
    """
    iban = normalize_iban(iban)

    # Egyptian IBAN must contain exactly 29 characters.
    if not re.fullmatch(r"EG\d{27}", iban):
        return False

    return iban_mod97(iban) == 1


def get_iban_bank_code(iban):
    """Extract the four-digit bank code."""
    iban = normalize_iban(iban)

    if not validate_iban(iban):
        return None

    return iban[4:8]


def validate_bank_name(iban, bank_name):
    """
    Check whether the bank name matches
    the bank code in a valid IBAN.
    """
    bank_code = get_iban_bank_code(iban)

    if bank_code is None:
        return False

    expected_bank = BANK_CODES.get(bank_code)

    if expected_bank is None:
        return False

    return expected_bank.casefold() == bank_name.strip().casefold()
