/** Validate a tape against the bundled 0.1.0 JSON Schema subset. */

import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const SCHEMA_PATH = join(dirname(fileURLToPath(import.meta.url)), "..", "spec", "schema", "tape.schema.json");

export type JsonSchema = Record<string, unknown>;

export function loadSchema(): JsonSchema {
  return JSON.parse(readFileSync(SCHEMA_PATH, "utf8")) as JsonSchema;
}

export function validateSchema(instance: unknown, schema?: JsonSchema): string[] {
  const root = schema ?? loadSchema();
  const errors: string[] = [];
  validate(instance, root, root, "$", errors);
  return errors;
}

function validate(
  instance: unknown,
  schema: JsonSchema,
  root: JsonSchema,
  path: string,
  errors: string[],
): void {
  if (typeof schema.$ref === "string") {
    validate(instance, resolve(root, schema.$ref), root, path, errors);
    return;
  }
  if (Array.isArray(schema.allOf)) {
    for (const child of schema.allOf) {
      if (isSchema(child)) {
        validate(instance, child, root, path, errors);
      }
    }
  }
  if (isSchema(schema.if)) {
    const probe: string[] = [];
    validate(instance, schema.if, root, path, probe);
    const branch = probe.length === 0 ? schema.then : schema.else;
    if (isSchema(branch)) {
      validate(instance, branch, root, path, errors);
    }
  }
  if ("const" in schema && !equal(instance, schema.const)) {
    errors.push(`${path} must be ${pythonRepr(schema.const)}`);
  }
  if (Array.isArray(schema.enum) && !schema.enum.some((item) => equal(instance, item))) {
    errors.push(`${path} is not an allowed value`);
  }
  const expected = schema.type;
  if (typeof expected === "string" && !isType(instance, expected)) {
    errors.push(`${path} must be ${expected}`);
    return;
  }
  if (typeof instance === "string") {
    if (typeof schema.minLength === "number" && instance.length < schema.minLength) {
      errors.push(`${path} is shorter than ${schema.minLength}`);
    }
    if (typeof schema.maxLength === "number" && instance.length > schema.maxLength) {
      errors.push(`${path} is longer than ${schema.maxLength}`);
    }
    if (typeof schema.pattern === "string" && !new RegExp(schema.pattern).test(instance)) {
      errors.push(`${path} does not match ${schema.pattern}`);
    }
  }
  if (isType(instance, "integer") || isType(instance, "number")) {
    if (typeof schema.minimum === "number" && (instance as number) < schema.minimum) {
      errors.push(`${path} must be at least ${schema.minimum}`);
    }
  }
  if (Array.isArray(instance)) {
    if (typeof schema.minItems === "number" && instance.length < schema.minItems) {
      errors.push(`${path} must contain at least ${schema.minItems} items`);
    }
    if (schema.uniqueItems === true && new Set(instance.map((item) => dumpsSorted(item))).size !== instance.length) {
      errors.push(`${path} must contain unique items`);
    }
    if (isSchema(schema.items)) {
      instance.forEach((item, index) => {
        validate(item, schema.items as JsonSchema, root, `${path}[${index}]`, errors);
      });
    }
  }
  if (isObject(instance)) {
    const required = Array.isArray(schema.required) ? schema.required : [];
    for (const key of required) {
      if (typeof key === "string" && !(key in instance)) {
        errors.push(`${path}.${key} is required`);
      }
    }
    const properties = isSchema(schema.properties) ? schema.properties : {};
    for (const [key, child] of Object.entries(properties)) {
      if (key in instance && isSchema(child)) {
        validate(instance[key], child, root, `${path}.${key}`, errors);
      }
    }
    if (schema.additionalProperties === false) {
      for (const key of Object.keys(instance)) {
        if (!(key in properties)) {
          errors.push(`${path}.${key} is not allowed`);
        }
      }
    }
  }
}

function resolve(root: JsonSchema, ref: string): JsonSchema {
  if (!ref.startsWith("#/")) {
    throw new Error(`unsupported schema ref ${ref}`);
  }
  let node: unknown = root;
  for (const part of ref.slice(2).split("/")) {
    if (!isObject(node) || !(part in node)) {
      throw new Error(`schema ref ${ref} is not an object`);
    }
    node = node[part];
  }
  if (!isSchema(node)) {
    throw new Error(`schema ref ${ref} is not an object`);
  }
  return node;
}

function isType(instance: unknown, expected: string): boolean {
  if (expected === "object") {
    return isObject(instance);
  }
  if (expected === "array") {
    return Array.isArray(instance);
  }
  if (expected === "string") {
    return typeof instance === "string";
  }
  if (expected === "boolean") {
    return typeof instance === "boolean";
  }
  if (expected === "integer") {
    return typeof instance === "number" && Number.isInteger(instance);
  }
  if (expected === "number") {
    return typeof instance === "number";
  }
  if (expected === "null") {
    return instance === null;
  }
  return true;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isSchema(value: unknown): value is JsonSchema {
  return isObject(value);
}

function equal(left: unknown, right: unknown): boolean {
  return dumpsSorted(left) === dumpsSorted(right);
}

function pythonRepr(value: unknown): string {
  if (typeof value === "string") {
    return `'${value}'`;
  }
  return String(value);
}

function dumpsSorted(value: unknown): string {
  if (value === null || typeof value !== "object") {
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    return "[" + value.map((item) => dumpsSorted(item)).join(", ") + "]";
  }
  const record = value as Record<string, unknown>;
  const keys = Object.keys(record).sort();
  return "{" + keys.map((key) => JSON.stringify(key) + ": " + dumpsSorted(record[key])).join(", ") + "}";
}
