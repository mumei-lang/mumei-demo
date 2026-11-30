import { createInterface } from "node:readline";
import { pathToFileURL } from "node:url";
import path from "node:path";

const tree = process.argv[2];
const thrown = (fn) => { try { return [true, fn()]; } catch (error) { return [false, error]; } };

for await (const line of createInterface({ input: process.stdin })) {
  if (!line.trim()) continue;
  const req = JSON.parse(line);
  const v = req.values;
  const isItem = req.case === "TS03-D04";
  const isDiscount = req.case === "TS03-D09";
  const isPage = req.case === "TS01-D12";
  const isClicks = req.case === "TS02-D05";
  const isTaxRate = req.case === "TS03-D03";
  const source = isPage ? "board.ts" : isClicks ? "links.ts"
    : isItem || isDiscount || isTaxRate ? "pricing.ts" : "board.ts";
  const module = await import(pathToFileURL(path.join(tree, source)).href);
  const raw = isItem
    ? { sku: "SKU-1", unitPrice: 100, quantity: v.quantity }
    : v.missing ? undefined : v.numeric ? v.value : "not-a-number";
  const items = isPage ? Array.from({ length: v.n }, (_, i) => i) : null;
  const [ok, result] = thrown(() => isDiscount
    ? module.applyDiscount(v.amount, v.percent)
    : isTaxRate ? module.effectiveTaxRate(v.tax, v.net)
      : isClicks ? module.clicksPerDay(v.clicks, v.created_at, v.now)
        : isPage ? module.paginate(items, v.page, v.size).length
          : isItem ? module.parseItem(raw) : module.parsePriority(raw));
  const value = isItem ? result?.quantity : result;
  const model_result = isDiscount
    ? ok ? Number.isInteger(value) ? { ok: true, value } : null : { ok: false, value: 0 }
    : isPage || isClicks || isTaxRate
      ? ok && Number.isInteger(value) ? value : null
      : ok ? Number.isInteger(value) ? { ok: true, value } : null : { ok: false, value: 0 };
  const observed = isDiscount
    ? `applyDiscount(${v.amount}, ${v.percent}) -> ${ok ? result : result?.message}`
    : isTaxRate
      ? `effectiveTaxRate(${v.tax}, ${v.net}) -> ${ok ? result : result?.message}`
      : isClicks
        ? `clicksPerDay(${v.clicks}, ${v.created_at}, ${v.now}) -> ${ok ? result : result?.message}`
        : isPage
          ? `paginate(n=${v.n}, page=${v.page}, size=${v.size}) -> ${ok ? value : result?.message}`
          : isItem
            ? `parseItem(quantity=${v.quantity}) -> ${ok ? value : result?.message}`
            : `parsePriority(${JSON.stringify(raw)}) -> ${ok ? result : result?.message}`;
  console.log(JSON.stringify({ case: req.case, model_result, observed }));
}
