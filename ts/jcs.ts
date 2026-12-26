/** RFC 8785 JSON Canonicalization Scheme. */

export function canonicalJson(value: unknown): Uint8Array {
  return new TextEncoder().encode(serialize(value));
}

export function serialize(value: unknown): string {
  if (value === null) {
    return "null";
  }
  if (value === true) {
    return "true";
  }
  if (value === false) {
    return "false";
  }
  if (typeof value === "string") {
    return serializeString(value);
  }
  if (typeof value === "number") {
    return serializeNumber(value);
  }
  if (Array.isArray(value)) {
    return "[" + value.map((item) => serialize(item)).join(",") + "]";
  }
  if (isObject(value)) {
    const keys = Object.keys(value).sort(utf16Compare);
    return (
      "{" +
      keys.map((key) => serializeString(key) + ":" + serialize(value[key])).join(",") +
      "}"
    );
  }
  throw new TypeError(`JCS cannot serialize ${typeof value}`);
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function utf16Compare(left: string, right: string): number {
  const a = utf16Bytes(left);
  const b = utf16Bytes(right);
  const n = Math.min(a.length, b.length);
  for (let i = 0; i < n; i += 1) {
    if (a[i] !== b[i]) {
      return a[i] - b[i];
    }
  }
  return a.length - b.length;
}

function utf16Bytes(value: string): Uint8Array {
  const out = new Uint8Array(value.length * 2);
  for (let i = 0; i < value.length; i += 1) {
    const code = value.charCodeAt(i);
    out[i * 2] = (code >> 8) & 0xff;
    out[i * 2 + 1] = code & 0xff;
  }
  return out;
}

function serializeString(value: string): string {
  let out = '"';
  for (const char of value) {
    const code = char.codePointAt(0) ?? 0;
    if (char === '"') {
      out += '\\"';
    } else if (char === "\\") {
      out += "\\\\";
    } else if (char === "\b") {
      out += "\\b";
    } else if (char === "\t") {
      out += "\\t";
    } else if (char === "\n") {
      out += "\\n";
    } else if (char === "\f") {
      out += "\\f";
    } else if (char === "\r") {
      out += "\\r";
    } else if (code < 0x20) {
      out += "\\u" + code.toString(16).padStart(4, "0");
    } else {
      out += char;
    }
  }
  return out + '"';
}

function serializeNumber(value: number): string {
  if (!Number.isFinite(value)) {
    throw new ValueError("JCS does not allow NaN or Infinity");
  }
  if (value === 0) {
    return "0";
  }
  const sign = value < 0 ? "-" : "";
  const text = String(Math.abs(value));
  if (text.includes("e")) {
    const [mantissa, exponent] = text.split("e");
    const exponentValue = Number.parseInt(exponent, 10);
    let digits = mantissa.replace(".", "");
    if (mantissa.startsWith("0")) {
      digits = digits.replace(/^0+/, "") || "0";
    }
    const point = mantissa.indexOf(".");
    const n = point === -1 ? exponentValue + 1 : exponentValue + point;
    return sign + esFromDigits(digits, n);
  }
  if (!text.includes(".")) {
    return sign + text;
  }
  const [whole, fraction] = text.split(".");
  const digits = (whole + fraction).replace(/^0+/, "") || "0";
  let n: number;
  if (whole === "0") {
    n = -(fraction.length - fraction.replace(/^0+/, "").length);
  } else {
    n = whole.length;
  }
  return sign + esFromDigits(digits, n);
}

function esFromDigits(digits: string, n: number): string {
  digits = digits.replace(/0+$/, "") || "0";
  const k = digits.length;
  if (k <= n && n <= 21) {
    return digits + "0".repeat(n - k);
  }
  if (0 < n && n <= 21) {
    return digits.slice(0, n) + "." + digits.slice(n);
  }
  if (-6 < n && n <= 0) {
    return "0." + "0".repeat(-n) + digits;
  }
  const exponent = n - 1;
  const sign = exponent >= 0 ? "+" : "-";
  if (k === 1) {
    return `${digits}e${sign}${Math.abs(exponent)}`;
  }
  return `${digits[0]}.${digits.slice(1)}e${sign}${Math.abs(exponent)}`;
}

export class ValueError extends Error {}
