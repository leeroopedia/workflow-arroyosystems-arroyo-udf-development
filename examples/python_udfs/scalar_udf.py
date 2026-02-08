"""
Example: Python Scalar UDF

Demonstrates a basic Python UDF using the @udf decorator.
Python UDFs are executed via PyO3/PyArrow and provide access
to the full Python ecosystem without requiring compilation.

Usage in SQL:
    SELECT mask_email(email) FROM users;

Source pattern: arroyo-udf-python/python/arroyo_udf.py
"""

from arroyo_udf import udf


@udf
def mask_email(email: str) -> str:
    """Mask an email address for privacy.

    Replaces the local part of an email with asterisks,
    keeping only the first and last characters.

    Args:
        email: Full email address string.

    Returns:
        Masked email string.
    """
    if not email or "@" not in email:
        return email

    local, domain = email.split("@", 1)
    if len(local) <= 2:
        masked_local = "*" * len(local)
    else:
        masked_local = local[0] + "*" * (len(local) - 2) + local[-1]

    return f"{masked_local}@{domain}"
