import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { actionId, checkTape, digestJson } from "../../ts/check.ts";
import { serialize } from "../../ts/jcs.ts";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const EXAMPLES = join(ROOT, "spec", "examples");

function load(name: string): Record<string, unknown> {
  return JSON.parse(readFileSync(join(EXAMPLES, name), "utf8")) as Record<string, unknown>;
}

test("valid example tapes pass", () => {
  for (const name of [
    "l1-record.runproof.json",
    "minimal-chat.runproof.json",
    "tool-timeout.runproof.json",
    "replay.runproof.json",
  ]) {
    assert.deepEqual(checkTape(load(name)), [], name);
  }
});

test("invalid timeout retry tape fails", () => {
  const errors = checkTape(load("invalid-timeout-retry.runproof.json"));
  assert.ok(errors.some((error) => error.includes("timeout")));
});

test("RFC 8785 canonical form matches the Python checker samples", () => {
  assert.equal(serialize({ b: 1, a: 2 }), '{"a":2,"b":1}');
  assert.equal(
    digestJson({
      model: "qwen3",
      messages: [{ role: "user", content: "Email the receipt" }],
      sampling: {},
    }),
    "sha256:4bb4cd0c76aa2266e6dba28cce318f2f2e7324b8ebbfb1898b74ae4e0270a4b4",
  );
  assert.equal(
    actionId("0193f0a0-7c2a-7b11-8d44-2f6c1a9b0e20", "send_email", { to: "a@example.com" }),
    "sha256:f7fb7cbcc180c7e7895b4bc5bd2117a61b503e4f8e97f58223cfa171d87bfcd9",
  );
  assert.equal(serialize(0), "0");
  assert.equal(serialize(1e-7), "1e-7");
  assert.equal(serialize(1e21), "1e+21");
  assert.equal(serialize(1.5), "1.5");
});

test("retry after an unknown outcome is rejected", () => {
  const tape = load("tool-timeout.runproof.json");
  const events = tape.events as Record<string, unknown>[];
  const retry = structuredClone(events[2]);
  retry.event_id = "0193f0a0-7c2a-7b11-8d44-2f6c1a9b0e25";
  retry.seq = 4;
  retry.attempt = 2;
  retry.status = "ok";
  delete retry.error;
  retry.result = { sent: true };
  events.splice(3, 0, retry);
  events[4].seq = 5;
  (tape.totals as Record<string, unknown>).tool_calls = 2;
  const errors = checkTape(tape);
  assert.ok(errors.some((error) => error.includes("unknown")));
});
