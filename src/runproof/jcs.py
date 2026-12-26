"""RFC 8785 JSON Canonicalization Scheme."""

from __future__ import annotations

import math
from typing import Any


def canonical_json(value: Any) -> bytes:
    return _serialize(value).encode("utf-8")


def _serialize(value: Any) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return _serialize_string(value)
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, float):
        return _serialize_number(value)
    if isinstance(value, list):
        return "[" + ",".join(_serialize(item) for item in value) + "]"
    if isinstance(value, dict):
        keys = sorted(value, key=_utf16_key)
        return "{" + ",".join(_serialize_string(str(key)) + ":" + _serialize(value[key]) for key in keys) + "}"
    raise TypeError(f"JCS cannot serialize {type(value).__name__}")


def _utf16_key(key: Any) -> bytes:
    if not isinstance(key, str):
        raise TypeError("JCS object keys must be strings")
    return key.encode("utf-16-be")


def _serialize_string(value: str) -> str:
    out = ['"']
    for char in value:
        code = ord(char)
        if char == '"':
            out.append('\\"')
        elif char == "\\":
            out.append("\\\\")
        elif char == "\b":
            out.append("\\b")
        elif char == "\t":
            out.append("\\t")
        elif char == "\n":
            out.append("\\n")
        elif char == "\f":
            out.append("\\f")
        elif char == "\r":
            out.append("\\r")
        elif code < 0x20:
            out.append(f"\\u{code:04x}")
        else:
            out.append(char)
    out.append('"')
    return "".join(out)


def _serialize_number(value: float) -> str:
    if not math.isfinite(value):
        raise ValueError("JCS does not allow NaN or Infinity")
    if value == 0.0:
        return "0"
    sign = "-" if value < 0 else ""
    text = repr(abs(value))
    if "e" in text:
        mantissa, exponent = text.split("e")
        exponent_value = int(exponent)
        digits = mantissa.replace(".", "")
        # Convert Python's scientific form into the ES6 form required by RFC 8785.
        if mantissa.startswith("0"):
            digits = digits.lstrip("0") or "0"
        point = mantissa.find(".")
        n = exponent_value + 1 if point == -1 else exponent_value + point
        return sign + _es_from_digits(digits, n)
    if text.endswith(".0"):
        return sign + text[:-2]
    if "." not in text:
        return sign + text
    whole, fraction = text.split(".")
    digits = (whole + fraction).lstrip("0") or "0"
    n = len(whole.lstrip("0")) if whole != "0" else -len(fraction) + len(fraction.lstrip("0"))
    if whole == "0":
        n = - (len(fraction) - len(fraction.lstrip("0")))
    else:
        n = len(whole)
    return sign + _es_from_digits(digits, n)


def _es_from_digits(digits: str, n: int) -> str:
    digits = digits.rstrip("0") or "0"
    k = len(digits)
    if k <= n <= 21:
        return digits + ("0" * (n - k))
    if 0 < n <= 21:
        return digits[:n] + "." + digits[n:]
    if -6 < n <= 0:
        return "0." + ("0" * (-n)) + digits
    exponent = n - 1
    sign = "+" if exponent >= 0 else "-"
    if k == 1:
        return f"{digits}e{sign}{abs(exponent)}"
    return f"{digits[0]}.{digits[1:]}e{sign}{abs(exponent)}"
