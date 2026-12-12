import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import ts from "typescript";

const source = await readFile(new URL("../src/lib/sse.ts", import.meta.url), "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext },
}).outputText;
const { parseSseChunk } = await import(
  `data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`
);

test("parses complete events and preserves an incomplete event", () => {
  const parsed = parseSseChunk(
    'event: progress\ndata: {"type":"node_start"}\n\nevent: result\ndata:',
  );

  assert.deepEqual(parsed.events, [
    { event: "progress", data: '{"type":"node_start"}' },
  ]);
  assert.equal(parsed.rest, "event: result\ndata:");
});

test("parses an event completed by the next chunk, including CRLF", () => {
  const first = parseSseChunk("event: result\r\ndata: {\"answer\":");
  const second = parseSseChunk(`${first.rest} "ok"}\r\n\r\n`);

  assert.deepEqual(first.events, []);
  assert.deepEqual(second.events, [
    { event: "result", data: '{"answer": "ok"}' },
  ]);
  assert.equal(second.rest, "");
});

test("joins multiple data lines and ignores comments", () => {
  const parsed = parseSseChunk(": keep-alive\nevent: progress\ndata: first\ndata: second\n\n");

  assert.deepEqual(parsed.events, [
    { event: "progress", data: "first\nsecond" },
  ]);
});
