// Exact nonnegative rates. The planner works in fractions, so typed values are never rounded.
const gcd = (a, b) => { while (b) [a, b] = [b, a % b]; return a; };
const reduce = (n, d) => { const g = gcd(n, d) || 1n; return { n: n / g, d: d / g }; };

export function parseRate(value) {
  const text = String(value).trim();
  if (text.length > 80) return null;
  let m = /^(\d+)\/(\d+)$/.exec(text);
  if (m) return BigInt(m[2]) === 0n ? null : reduce(BigInt(m[1]), BigInt(m[2]));
  m = /^(\d+)(?:\.(\d+))?$/.exec(text);
  return m ? reduce(BigInt(m[1] + (m[2] ?? "")), 10n ** BigInt(m[2]?.length ?? 0)) : null;
}

export const rateText = ({ n, d }) => (d === 1n ? `${n}` : `${n}/${d}`);

export function percentToRate(value) {
  const rate = parseRate(value);
  return rate && rateText(reduce(rate.n, rate.d * 100n));
}

export function compareRates(a, b) {
  const left = a.n * b.d, right = b.n * a.d;
  return left < right ? -1 : left > right ? 1 : 0;
}

export function toNumber(value) {
  if (typeof value === "number") return value;
  const [n, d = "1"] = String(value).split("/");
  return Number(n) / Number(d);
}

const DECIMAL = new Intl.NumberFormat("en-US", { maximumFractionDigits: 3 });

export function formatRate(value) {
  const number = toNumber(value);
  return number > 0 && number < 0.001 ? "<0.001" : DECIMAL.format(number);
}
