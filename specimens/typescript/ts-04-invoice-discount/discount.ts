// Invoice discount application — measurement-corpus host source.
// applyDiscount reduces the amount by percent, returning the discounted value.
export interface Parsed {
  ok: boolean;
  value: number;
}

export function applyDiscount(amount: number, percent: number): Parsed {
  const value = amount - Math.floor((amount * percent) / 100);
  return { ok: true, value };
}

if (process.argv[1] && process.argv[1].endsWith("discount.ts")) {
  const [amount, percent] = process.argv.slice(2).map(Number);
  console.log(JSON.stringify(applyDiscount(amount, percent)));
}
