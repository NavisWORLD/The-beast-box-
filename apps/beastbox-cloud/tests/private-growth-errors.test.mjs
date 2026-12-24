import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { safePrivateGrowthError } from "../lib/cosmos/private-growth-errors.mjs";

test("safe private growth diagnostics retain Azure code and status only", () => {
  const error = Object.assign(new Error("secret connection string must never be logged"), {
    code: "ContainerNotFound",
    statusCode: 404,
  });
  assert.deepEqual(safePrivateGrowthError(error), {
    error_name: "Error",
    error_code: "ContainerNotFound",
    http_status: 404,
  });
});

test("safe private growth diagnostics discard unsafe values and message", () => {
  const error = Object.assign(new Error("https://account.blob.core.windows.net/?sig=secret"), {
    name: "RestError",
    code: "https://bad.example/?sig=secret",
    statusCode: 403,
  });
  const safe = safePrivateGrowthError(error);
  assert.deepEqual(safe, {
    error_name: "RestError",
    error_code: null,
    http_status: 403,
  });
  assert.equal(JSON.stringify(safe).includes("secret"), false);
});

test("scheduled private growth uses the pinned primary Azure resolver", async () => {
  const source = await readFile(new URL("../scripts/private-cosmos-growth.mjs", import.meta.url), "utf8");
  assert.match(source, /primaryStorageConfig/);
  assert.match(source, /safePrivateGrowthError/);
  assert.doesNotMatch(source, /storageConfig\(/);
});
