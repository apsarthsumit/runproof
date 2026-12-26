/** Conformance checks for Runproof tape 0.1.0. */

import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { canonicalJson } from "./jcs.ts";
import { validateSchema } from "./schema.ts";

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const TIME_RE = /^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?Z$/;
const DIGEST_RE = /^sha256:[0-9a-f]{64}$/;
const EVENT_TYPES = new Set([
  "run.start",
  "model.call",
  "retrieval",
  "tool.call",
  "approval",
  "eval.judge",
  "run.end",
]);
const STATUSES = new Set(["ok", "error", "unknown", "cancelled"]);

type Tape = Record<string, unknown>;
type Event = Record<string, unknown>;

export function digestJson(value: unknown): string {
  return "sha256:" + createHash("sha256").update(canonicalJson(value)).digest("hex");
}

export function actionId(runId: string, toolName: string, argumentsValue: unknown): string {
  return digestJson({
    run_id: runId,
    tool_name: toolName,
    arguments: argumentsValue == null ? {} : argumentsValue,
  });
}

export function checkTape(tape: unknown): string[] {
  const errors: string[] = [];
  if (!isObject(tape)) {
    return ["tape must be a JSON object"];
  }

  errors.push(...validateSchema(tape).map((error) => `schema: ${error}`));

  if (tape.spec !== "runproof-tape") {
    errors.push("spec must be runproof-tape");
  }
  const version = tape.spec_version;
  if (typeof version !== "string" || !version.startsWith("0.1.")) {
    errors.push("spec_version must be a 0.1.x version");
  }
  if (!UUID_RE.test(String(tape.run_id ?? ""))) {
    errors.push("run_id must be a lowercase UUID");
  }
  if (!validTimestamp(tape.created_at)) {
    errors.push("created_at must be an RFC 3339 UTC timestamp");
  }

  const producer = tape.producer;
  if (!isObject(producer) || !producer.name || !producer.version) {
    errors.push("producer.name and producer.version are required");
  }

  let conformance = tape.conformance;
  if (!Array.isArray(conformance) || !conformance.includes("L1")) {
    errors.push("conformance must include L1");
    conformance = [];
  }
  const levels = new Set(conformance);

  const subject = tape.subject;
  if (!isObject(subject) || !["chat", "rag", "agent", "eval"].includes(String(subject.kind))) {
    errors.push("subject.kind must be chat, rag, agent, or eval");
  }

  const privacy = tape.privacy;
  if (!isObject(privacy) || typeof privacy.content_captured !== "boolean") {
    errors.push("privacy.content_captured must be a boolean");
  } else if (!Array.isArray(privacy.redactions)) {
    errors.push("privacy.redactions must be an array");
  }

  const events = tape.events;
  if (!Array.isArray(events) || events.length < 2) {
    errors.push("events must contain at least run.start and run.end");
    return errors;
  }

  const seenIds = new Set<string>();
  events.forEach((event, offset) => {
    const index = offset + 1;
    const prefix = `events[${index - 1}]`;
    if (!isObject(event)) {
      errors.push(`${prefix} must be an object`);
      return;
    }
    if (event.seq !== index) {
      errors.push(`${prefix}.seq must be ${index}`);
    }
    const eventId = event.event_id;
    if (!UUID_RE.test(String(eventId ?? ""))) {
      errors.push(`${prefix}.event_id must be a lowercase UUID`);
    } else if (seenIds.has(String(eventId))) {
      errors.push(`${prefix}.event_id is duplicated`);
    } else {
      seenIds.add(String(eventId));
    }
    if (!EVENT_TYPES.has(String(event.type))) {
      errors.push(`${prefix}.type is not a known event type`);
    }
    if (!STATUSES.has(String(event.status))) {
      errors.push(`${prefix}.status is not a known status`);
    }
    if (!validTimestamp(event.started_at)) {
      errors.push(`${prefix}.started_at must be an RFC 3339 UTC timestamp`);
    }
    if ("ended_at" in event && !validTimestamp(event.ended_at)) {
      errors.push(`${prefix}.ended_at must be an RFC 3339 UTC timestamp`);
    }
  });

  const first = events[0];
  const last = events[events.length - 1];
  if (!isObject(first) || first.type !== "run.start") {
    errors.push("the first event must be run.start");
  }
  if (!isObject(last) || last.type !== "run.end") {
    errors.push("the last event must be run.end");
  }

  const contentOn = isObject(privacy) && privacy.content_captured === true;

  let modelCalls = 0;
  let toolCalls = 0;
  let inputTokens = 0;
  let outputTokens = 0;
  let cacheRead = 0;
  let knownCost = 0;
  let costComplete = true;
  const attempts = new Map<string, number>();
  const unresolved = new Set<string>();
  let missingUsage = false;
  const redacted = isObject(privacy) && Array.isArray(privacy.redactions) && privacy.redactions.length > 0;

  events.forEach((event, index) => {
    if (!isObject(event)) {
      return;
    }
    const prefix = `events[${index}]`;
    const kind = event.type;
    if (kind === "model.call") {
      modelCalls += 1;
      for (const field of ["provider", "request_model", "operation"]) {
        if (!event[field]) {
          errors.push(`${prefix}.${field} is required on model.call`);
        }
      }
      if (contentOn && !("input_messages" in event)) {
        errors.push(`${prefix}.input_messages is required when content is captured`);
      }
      if (contentOn && event.status === "ok" && !("output_messages" in event)) {
        errors.push(`${prefix}.output_messages is required when content is captured`);
      }
      if ("request_digest" in event && !DIGEST_RE.test(String(event.request_digest ?? ""))) {
        errors.push(`${prefix}.request_digest must be a sha256 digest`);
      } else if (
        "request_digest" in event &&
        "input_messages" in event &&
        !(isObject(privacy) && Array.isArray(privacy.redactions) && privacy.redactions.length > 0)
      ) {
        try {
          const expectedDigest = digestJson({
            model: event.request_model,
            messages: event.input_messages,
            sampling: event.sampling || {},
          });
          if (event.request_digest !== expectedDigest) {
            errors.push(`${prefix}.request_digest does not match the recorded request`);
          }
        } catch (exc) {
          errors.push(`${prefix}.request_digest could not be recomputed: ${errorMessage(exc)}`);
        }
      }
      if (event.status === "ok" && !("usage" in event)) {
        missingUsage = true;
      }
      const usage = event.usage;
      if (isObject(usage)) {
        for (const field of [
          "input_tokens",
          "output_tokens",
          "cache_read_input_tokens",
          "cache_write_input_tokens",
          "reasoning_output_tokens",
        ]) {
          if (field in usage && (!isInt(usage[field]) || (usage[field] as number) < 0)) {
            errors.push(`${prefix}.usage.${field} must be a non-negative integer`);
          }
        }
        inputTokens += isInt(usage.input_tokens) ? (usage.input_tokens as number) : 0;
        outputTokens += isInt(usage.output_tokens) ? (usage.output_tokens as number) : 0;
        cacheRead += isInt(usage.cache_read_input_tokens) ? (usage.cache_read_input_tokens as number) : 0;
      }
      const cost = event.cost;
      const amount = isObject(cost) ? cost.amount : undefined;
      if (isObject(cost) && isNumber(amount)) {
        knownCost += Number(amount);
      } else {
        costComplete = false;
      }
      if (!contentOn && ("input_messages" in event || "output_messages" in event)) {
        errors.push(`${prefix} contains model content while privacy.content_captured is false`);
      }
    } else if (kind === "retrieval") {
      if (!isInt(event.hit_count) || (event.hit_count as number) < 0) {
        errors.push(`${prefix}.hit_count must be a non-negative integer`);
      }
      if (!contentOn && ("query" in event || "hits" in event)) {
        errors.push(`${prefix} contains retrieval content while privacy.content_captured is false`);
      }
      if (event.empty !== (event.hit_count === 0)) {
        errors.push(`${prefix}.empty must be true exactly when hit_count is 0`);
      }
      if (contentOn && !("query" in event)) {
        errors.push(`${prefix}.query is required when content is captured`);
      }
    } else if (kind === "tool.call") {
      toolCalls += 1;
      if (!event.tool_name) {
        errors.push(`${prefix}.tool_name is required`);
      }
      if (contentOn && !("arguments" in event)) {
        errors.push(`${prefix}.arguments is required when content is captured`);
      }
      if (!contentOn && ("arguments" in event || "result" in event)) {
        errors.push(`${prefix} contains tool content while privacy.content_captured is false`);
      }
      if (levels.has("L3")) {
        if (typeof event.side_effect !== "boolean") {
          errors.push(`${prefix}.side_effect must be a boolean at L3`);
        }
        if (!isInt(event.attempt) || (event.attempt as number) < 1) {
          errors.push(`${prefix}.attempt must be an integer starting at 1 at L3`);
        }
        if (event.side_effect === true) {
          const recordedId = event.action_id;
          if (!DIGEST_RE.test(String(recordedId ?? ""))) {
            errors.push(`${prefix}.action_id must be a sha256 digest`);
          } else if ("arguments" in event && !redacted) {
            try {
              const expected = actionId(String(tape.run_id), String(event.tool_name), event.arguments);
              if (recordedId !== expected) {
                errors.push(`${prefix}.action_id does not match the canonical action digest`);
              }
            } catch (exc) {
              errors.push(`${prefix}.action_id could not be recomputed: ${errorMessage(exc)}`);
            }
          }
          const attempt = event.attempt;
          const previous = attempts.get(String(recordedId)) ?? 0;
          if (attempt !== previous + 1) {
            errors.push(`${prefix}.attempt must be ${previous + 1} for this action_id`);
          }
          attempts.set(String(recordedId), previous + 1);
          if (unresolved.has(String(recordedId)) && event.status !== "unknown") {
            errors.push(`${prefix} retries an action whose earlier outcome was unknown`);
          }
          if (event.status === "unknown") {
            unresolved.add(String(recordedId));
          }
          if (event.status !== "unknown" && looksLikeTimeout(event)) {
            errors.push(
              `${prefix} records a timeout as ${event.status}; a timeout after send must be unknown`,
            );
          }
        }
      }
    } else if (kind === "approval") {
      if (!["approve", "reject", "edit"].includes(String(event.decision))) {
        errors.push(`${prefix}.decision must be approve, reject, or edit`);
      }
      if (!DIGEST_RE.test(String(event.action_id ?? ""))) {
        errors.push(`${prefix}.action_id must be a sha256 digest`);
      }
      if (!DIGEST_RE.test(String(event.reviewed_digest ?? ""))) {
        errors.push(`${prefix}.reviewed_digest must be a sha256 digest`);
      } else if (!redacted) {
        const reviewed = reviewedCall(events, event.action_id);
        if (reviewed) {
          try {
            const expectedReview = digestJson({
              tool_name: reviewed.tool_name,
              arguments: reviewed.arguments == null ? {} : reviewed.arguments,
            });
            if (event.reviewed_digest !== expectedReview) {
              errors.push(`${prefix}.reviewed_digest does not match the reviewed tool call`);
            }
          } catch (exc) {
            errors.push(`${prefix}.reviewed_digest could not be recomputed: ${errorMessage(exc)}`);
          }
        }
      }
    } else if (kind === "eval.judge") {
      if (!event.metric) {
        errors.push(`${prefix}.metric is required`);
      }
      if (event.parse_status !== "ok" && event.parse_status !== "error") {
        errors.push(`${prefix}.parse_status must be ok or error`);
      }
      if (event.parse_status === "ok" && !("score" in event)) {
        errors.push(`${prefix}.score is required when parse_status is ok`);
      }
      if ("score" in event && !isScore(event.score)) {
        errors.push(`${prefix}.score must be a number or a string`);
      }
      if (typeof event.score === "boolean") {
        errors.push(`${prefix}.score must be a number or a string`);
      }
      if (event.parse_status === "error" && "score" in event) {
        errors.push(`${prefix} must not include a score when parse_status is error`);
      }
      if (contentOn && !("raw_output" in event)) {
        errors.push(`${prefix}.raw_output is required when content is captured`);
      }
      if (!contentOn && "raw_output" in event) {
        errors.push(`${prefix} contains judge content while privacy.content_captured is false`);
      }
    }
  });

  const contentPresent = contentPresentIn(events);
  if (isObject(privacy) && typeof privacy.content_captured === "boolean") {
    if (privacy.content_captured === true && !contentPresent) {
      errors.push("privacy.content_captured is true but the tape contains no captured content");
    }
    if (privacy.content_captured === false && contentPresent) {
      errors.push("privacy.content_captured is false but the tape contains captured content");
    }
  }

  const totals = tape.totals;
  if (levels.has("L2") && !isObject(totals)) {
    errors.push("totals is required at L2");
  }
  if (isObject(totals)) {
    if (totals.model_calls !== modelCalls) {
      errors.push("totals.model_calls does not match model.call events");
    }
    if (totals.tool_calls !== toolCalls) {
      errors.push("totals.tool_calls does not match tool.call events");
    }
    if (totals.input_tokens !== inputTokens) {
      errors.push("totals.input_tokens does not match model.call usage");
    }
    if (totals.output_tokens !== outputTokens) {
      errors.push("totals.output_tokens does not match model.call usage");
    }
    if (totals.cache_read_input_tokens !== cacheRead) {
      errors.push("totals.cache_read_input_tokens does not match model.call usage");
    }
    const cost = totals.cost;
    if (!isObject(cost)) {
      errors.push("totals.cost is required when totals are present");
    } else {
      if (Boolean(cost.complete) !== costComplete) {
        errors.push("totals.cost.complete does not match known model-call costs");
      }
      if (costComplete && Math.abs(Number(cost.amount || 0) - knownCost) > 1e-9) {
        errors.push("totals.cost.amount does not match the sum of model-call costs");
      }
    }
    const accounting = totals.token_accounting;
    if (accounting != null && accounting !== "provider" && accounting !== "unknown") {
      errors.push("totals.token_accounting must be provider or unknown");
    }
    if (cacheRead && accounting !== "provider" && accounting !== "unknown") {
      errors.push("totals.token_accounting is required when cache-read tokens are present");
    }
    if (levels.has("L2") && missingUsage && accounting !== "unknown") {
      errors.push("totals.token_accounting must be unknown when a successful model.call omitted usage");
    }
  }

  if (isObject(last) && last.type === "run.end") {
    const expectedStatus = runStatus(events.slice(0, -1));
    if (last.status !== expectedStatus) {
      errors.push(`run.end status must be ${expectedStatus}`);
    }
  }

  if (levels.has("L3") && !levels.has("L2")) {
    errors.push("L3 requires L2");
  }
  if (levels.has("L4")) {
    if (!levels.has("L3")) {
      errors.push("L4 requires L3");
    }
    if (!isObject(privacy) || privacy.content_captured !== true) {
      errors.push("L4 requires privacy.content_captured to be true");
    }
    const replay = tape.replay;
    if (!isObject(replay)) {
      errors.push("replay is required at L4");
    } else {
      if (replay.mode !== "recorded_tools" && replay.mode !== "live_tools") {
        errors.push("replay.mode must be recorded_tools or live_tools");
      }
      if (!DIGEST_RE.test(String(replay.inputs_digest ?? ""))) {
        errors.push("replay.inputs_digest must be a sha256 digest");
      }
      const comparisons = replay.comparisons;
      if (!Array.isArray(comparisons)) {
        errors.push("replay.comparisons must be an array");
      } else {
        comparisons.forEach((comparison, index) => {
          const cprefix = `replay.comparisons[${index}]`;
          if (!isObject(comparison)) {
            errors.push(`${cprefix} must be an object`);
            return;
          }
          if (!isInt(comparison.event_seq)) {
            errors.push(`${cprefix}.event_seq must be an integer`);
          }
          if (!comparison.field) {
            errors.push(`${cprefix}.field is required`);
          }
          if (typeof comparison.equal !== "boolean") {
            errors.push(`${cprefix}.equal must be a boolean`);
          }
          for (const digestField of ["left_digest", "right_digest"]) {
            if (digestField in comparison && !DIGEST_RE.test(String(comparison[digestField] ?? ""))) {
              errors.push(`${cprefix}.${digestField} must be a sha256 digest`);
            }
          }
        });
      }
    }
  }

  const otel = tape.otel;
  if (isObject(otel)) {
    if ("trace_id" in otel && !/^[0-9a-f]{32}$/.test(String(otel.trace_id))) {
      errors.push("otel.trace_id must be 32 lowercase hex characters");
    }
    if ("span_id" in otel && !/^[0-9a-f]{16}$/.test(String(otel.span_id))) {
      errors.push("otel.span_id must be 16 lowercase hex characters");
    }
  }

  return errors;
}

function contentPresentIn(events: unknown[]): boolean {
  const fields: Record<string, string[]> = {
    "run.start": ["input", "input_messages"],
    "model.call": ["input_messages", "output_messages"],
    retrieval: ["query", "hits"],
    "tool.call": ["arguments", "result"],
    "eval.judge": ["raw_output"],
  };
  for (const event of events) {
    if (!isObject(event)) {
      continue;
    }
    for (const field of fields[String(event.type)] ?? []) {
      if (field in event) {
        return true;
      }
    }
  }
  return false;
}

function reviewedCall(events: unknown[], action: unknown): Event | null {
  for (const event of events) {
    if (isObject(event) && event.type === "tool.call" && event.action_id === action && "arguments" in event) {
      return event;
    }
  }
  return null;
}

function looksLikeTimeout(event: Event): boolean {
  const error = event.error;
  if (!isObject(error)) {
    return false;
  }
  const blob = `${error.type ?? ""} ${error.message ?? ""}`.toLowerCase();
  return ["timeout", "timed out", "deadline exceeded"].some((token) => blob.includes(token));
}

function validTimestamp(value: unknown): boolean {
  if (typeof value !== "string" || !TIME_RE.test(value)) {
    return false;
  }
  const match = TIME_RE.exec(value);
  if (!match) {
    return false;
  }
  const [datePart, timePart] = value.replace(/Z$/, "").split("T");
  const [year, month, day] = datePart.split("-").map((part) => Number.parseInt(part, 10));
  const [hour, minute, rest] = timePart.split(":");
  const second = Number.parseInt(rest.split(".")[0], 10);
  const hourN = Number.parseInt(hour, 10);
  const minuteN = Number.parseInt(minute, 10);
  if (month < 1 || month > 12 || day < 1 || day > 31 || hourN > 23 || minuteN > 59 || second > 59) {
    return false;
  }
  const utc = Date.UTC(year, month - 1, day, hourN, minuteN, second);
  const date = new Date(utc);
  return (
    date.getUTCFullYear() === year &&
    date.getUTCMonth() === month - 1 &&
    date.getUTCDate() === day &&
    date.getUTCHours() === hourN &&
    date.getUTCMinutes() === minuteN &&
    date.getUTCSeconds() === second
  );
}

function runStatus(events: unknown[]): string {
  const statuses = new Set(events.filter(isObject).map((event) => event.status));
  if (statuses.has("unknown")) {
    return "unknown";
  }
  if (statuses.has("error")) {
    return "error";
  }
  if (statuses.has("cancelled")) {
    return "cancelled";
  }
  return "ok";
}

function isObject(value: unknown): value is Tape {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isInt(value: unknown): boolean {
  return typeof value === "number" && Number.isInteger(value);
}

function isNumber(value: unknown): boolean {
  return typeof value === "number" && Number.isFinite(value);
}

function isScore(value: unknown): boolean {
  return typeof value === "number" || typeof value === "string";
}

function errorMessage(exc: unknown): string {
  return exc instanceof Error ? exc.message : String(exc);
}

function loadTape(path: string): unknown {
  return JSON.parse(readFileSync(path, "utf8"));
}

function main(argv: string[]): number {
  const tapePath = argv[0];
  if (!tapePath) {
    console.error("usage: node --experimental-strip-types ts/check.ts <tape>");
    return 2;
  }
  let tape: unknown;
  try {
    tape = loadTape(tapePath);
  } catch (exc) {
    console.error(`cannot read tape: ${errorMessage(exc)}`);
    return 2;
  }
  if (!isObject(tape)) {
    console.error("tape must be a JSON object");
    return 2;
  }
  const errors = checkTape(tape);
  if (errors.length) {
    for (const error of errors) {
      console.log(error);
    }
    return 1;
  }
  console.log(`ok ${tapePath}`);
  return 0;
}

const invoked = process.argv[1] ? pathToFileURL(process.argv[1]).href : "";
if (invoked && import.meta.url === invoked) {
  process.exit(main(process.argv.slice(2)));
}
