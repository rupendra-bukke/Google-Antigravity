"""Make the FINANCE_PIN_HASH value for the Finance page lock.

Run on your own computer (needs only Python 3, nothing to install):

    python scripts/make_pin_hash.py

It asks for the PIN twice without showing it, then prints one line that
starts with pbkdf2_sha256: . Paste that line into Render as FINANCE_PIN_HASH.
The PIN itself is not saved or printed anywhere.
"""

import base64
import getpass
import hashlib
import os
import sys

ITERATIONS = 300_000


def main() -> int:
    pin = getpass.getpass("New Finance PIN (4 to 8 digits): ").strip()
    if not (pin.isdigit() and 4 <= len(pin) <= 8):
        print("The PIN must be 4 to 8 digits.")
        return 1
    if getpass.getpass("Type it again: ").strip() != pin:
        print("The two PINs do not match.")
        return 1
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, ITERATIONS)
    print()
    print("Paste this into Render as FINANCE_PIN_HASH:")
    print(f"pbkdf2_sha256:{ITERATIONS}:{base64.b64encode(salt).decode()}:{base64.b64encode(digest).decode()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
