import assert from "node:assert/strict";
import fs from "node:fs";
import Module from "node:module";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import ts from "typescript";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const sourcePath = path.join(__dirname, "../lib/stream-reader.ts");
const source = fs.readFileSync(sourcePath, "utf8");
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;
const loaded = new Module(sourcePath);
loaded.filename = sourcePath;
loaded.paths = Module._nodeModulePaths(__dirname);
loaded._compile(compiled, sourcePath);
const { readChatStream } = loaded.exports;

function responseFromChunks(chunks) {
  const encoder = new TextEncoder();
  return new Response(new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  }));
}

test("parses split SSE events and reports completion", async () => {
  const tokens = [];
  const done = [];
  await readChatStream(
    responseFromChunks(['data: {"token":"Hel', 'lo"}\n\ndata: {"done":true,"sources":[],"rewritten_query":"q"}\n\n']),
    { onToken: (value) => tokens.push(value), onDone: (...args) => done.push(args) },
  );
  assert.deepEqual(tokens, ["Hello"]);
  assert.deepEqual(done, [[[], "q"]]);
});

test("throws the backend SSE error and does not report completion", async () => {
  const errors = [];
  let completed = false;
  await assert.rejects(
    readChatStream(
      responseFromChunks(['data: {"token":"Partial"}\n\n', 'data: {"error":"Không thể lưu câu trả lời"}\n\n']),
      {
        onToken: () => {},
        onDone: () => { completed = true; },
        onError: (error) => errors.push(error),
      },
    ),
    /Không thể lưu câu trả lời/,
  );
  assert.deepEqual(errors, ["Không thể lưu câu trả lời"]);
  assert.equal(completed, false);
});

test("rejects a stream that ends without done", async () => {
  await assert.rejects(
    readChatStream(responseFromChunks(['data: {"token":"Partial"}\n\n']), {
      onToken: () => {},
      onDone: () => {},
    }),
    /trước khi hoàn tất/,
  );
});

test("rejects a response without a readable body", async () => {
  await assert.rejects(
    readChatStream({ body: null }, { onToken: () => {}, onDone: () => {} }),
    /Không nhận được luồng trả lời/,
  );
});
