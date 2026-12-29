import test from "node:test";
import assert from "node:assert/strict";
import { compareRates, formatRate, parseRate, percentToRate, rateText, toNumber } from "../src/rational.mjs";

test("integers, decimals and fractions are kept exact", () => {
  assert.equal(rateText(parseRate("60")), "60");
  assert.equal(rateText(parseRate(" 12.50 ")), "25/2");
  assert.equal(rateText(parseRate("6/8")), "3/4");
  assert.equal(rateText(parseRate("0.1")), "1/10");
  assert.equal(rateText(parseRate(0)), "0");
});

test("anything the planner would reject is rejected", () => {
  for (const bad of ["", " ", "-1", "abc", "1/0", "1/2/3", "1e3", "1,000", "NaN", ".", "9".repeat(81)]) {
    assert.equal(parseRate(bad), null, bad);
  }
});

test("percent becomes an exact fraction", () => {
  assert.equal(percentToRate("25"), "1/4");
  assert.equal(percentToRate("12.5"), "1/8");
  assert.equal(percentToRate("0"), "0");
  assert.equal(percentToRate("-5"), null);
});

test("rates compare exactly", () => {
  assert.equal(compareRates(parseRate("1/3"), parseRate("0.333333333333333333")), 1);
  assert.equal(compareRates(parseRate("2/4"), parseRate("0.5")), 0);
  assert.equal(compareRates(parseRate("1"), parseRate("2")), -1);
});

test("exact strings are shown as short decimals", () => {
  assert.equal(formatRate("75/2"), "37.5");
  assert.equal(formatRate("7/15"), "0.467");
  assert.equal(formatRate("1200"), "1,200");
  assert.equal(formatRate(0.225), "0.225");
  assert.equal(toNumber("7/2"), 3.5);
});

test("a small shortage is never displayed as zero", () => {
  assert.equal(formatRate("1/100000"), "<0.001");
});
