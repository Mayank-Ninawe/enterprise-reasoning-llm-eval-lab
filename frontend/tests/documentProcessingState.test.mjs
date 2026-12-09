import assert from "node:assert/strict";
import { test } from "node:test";

import {
  getProcessingAvailabilityMessage,
  getSecurityScanLabel,
} from "../src/components/documents/documentProcessingState.ts";

test("queued processing is not described as complete", () => {
  const message = getProcessingAvailabilityMessage(["queued"], true);

  assert.match(message, /queued or in progress/);
  assert.doesNotMatch(message, /processing is complete/i);
});

test("running processing is not described as complete", () => {
  const message = getProcessingAvailabilityMessage(["processing"], true);

  assert.match(message, /queued or in progress/);
  assert.doesNotMatch(message, /processing is complete/i);
});

test("completed processing describes available OCR results accurately", () => {
  const message = getProcessingAvailabilityMessage(["succeeded"], true);

  assert.match(message, /processing is complete/i);
  assert.match(message, /OCR and available field extraction results are shown above/);
  assert.match(message, /not available yet/);
  assert.doesNotMatch(message, /No OCR/);
});

test("failed processing is never described as complete", () => {
  const message = getProcessingAvailabilityMessage(["failed"], true);

  assert.match(message, /failed processing/i);
  assert.doesNotMatch(message, /processing is complete/i);
});

test("missing status does not imply completed processing", () => {
  const message = getProcessingAvailabilityMessage([undefined], true);

  assert.match(message, /status is not available/i);
  assert.doesNotMatch(message, /processing is complete/i);
});

test("security scan label stays independent from OCR processing state", () => {
  const message = getProcessingAvailabilityMessage(["processing"], true);
  const scanLabel = getSecurityScanLabel("not_scanned");

  assert.match(message, /queued or in progress/);
  assert.equal(scanLabel, "Security scan: Not scanned");
});
