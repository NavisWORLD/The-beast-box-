import assert from "node:assert/strict";
import { test } from "node:test";
import { talkToBeast } from "../public/spark/shared/beast-talk.mjs";
import { createHer54Runtime } from "../public/spark/shared/unified-physics.mjs";

function jsonResponse(value, status = 200) {
  return new Response(JSON.stringify(value), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function brainBayFetch() {
  return async url => {
    if (String(url) === "/api/status") {
      return jsonResponse({ owner: true, backendReachable: true, providerKind: "model-a" });
    }
    if (String(url) === "/api/bridge/chat-start") {
      return jsonResponse({ state: "done", result: { response: "Model A reply" } });
    }
    throw new Error("Unexpected Brain Bay request: " + url);
  };
}

function ollamaFetch() {
  return async url => {
    if (String(url).endsWith("/api/chat")) {
      return jsonResponse({ done: true, model: "model-b", message: { content: "Model B reply" } });
    }
    throw new Error("Unexpected Ollama request: " + url);
  };
}

test("A to B to A model switching keeps one provider-independent HER54 workload", async () => {
  const runtime = createHer54Runtime();
  const inputText = "Run the same 54D physics workload";
  const common = { text: inputText, physicsRuntime: runtime };

  const a1 = await talkToBeast({
    ...common,
    route: "connected-brain-bay",
    fetchImpl: brainBayFetch(),
  });
  const b = await talkToBeast({
    ...common,
    route: "local-ollama",
    ollama: { url: "http://127.0.0.1:11434", model: "model-b" },
    fetchImpl: ollamaFetch(),
  });
  const a2 = await talkToBeast({
    ...common,
    route: "connected-brain-bay",
    fetchImpl: brainBayFetch(),
  });

  assert.equal(a1.ok, true);
  assert.equal(b.ok, true);
  assert.equal(a2.ok, true);
  assert.equal(a1.physics.tick, 1);
  assert.equal(b.physics.tick, 2);
  assert.equal(a2.physics.tick, 3);

  const expected = createHer54Runtime();
  expected.advance(inputText);
  expected.advance(inputText);
  const expectedThird = expected.advance(inputText);
  assert.deepEqual(a2.physics.state, expectedThird.state);
  assert.equal(a1.physics.dimensions.total, 54);
  assert.equal(a1.physics.dimensions.core, 12);
  assert.equal(a1.physics.dimensions.expansion, 42);
});

test("failed model turns do not advance HER54", async () => {
  const runtime = createHer54Runtime();
  const result = await talkToBeast({
    route: "connected-brain-bay",
    text: "failed turn",
    physicsRuntime: runtime,
    fetchImpl: async () => jsonResponse({ owner: false, backendReachable: false }, 401),
  });
  assert.equal(result.ok, false);
  assert.equal(runtime.snapshot().tick, 0);
});

test("teacher-only model calls do not double-advance the Beast exchange physics", async () => {
  const runtime = createHer54Runtime();
  const result = await talkToBeast({
    route: "connected-brain-bay",
    text: "one keeper turn",
    physicsRuntime: runtime,
    physicsEnabled: false,
    fetchImpl: brainBayFetch(),
  });
  assert.equal(result.ok, true);
  assert.equal(result.physics, undefined);
  assert.equal(runtime.snapshot().tick, 0);
});
