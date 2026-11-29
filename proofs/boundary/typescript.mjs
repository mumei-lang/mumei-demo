import { createInterface } from "node:readline";
import { pathToFileURL } from "node:url";
import path from "node:path";

const tree = process.argv[2];
const thrown = (fn) => { try { return [true, fn()]; } catch (error) { return [false, error]; } };

for await (const line of createInterface({ input: process.stdin })) {
  if (!line.trim()) continue;
  const req = JSON.parse(line);
  const v = req.values;
  const isDiscount = req.case === "TS03-D09";
  const source = isDiscount ? "pricing.ts" : "board.ts";
  const module = await import(pathToFileURL(path.join(tree, source)).href);
  const raw = v.missing ? undefined : v.numeric ? v.value : "not-a-number";
  const [ok, result] = thrown(() => isDiscount
    ? module.applyDiscount(v.amount, v.percent)
    : module.parsePriority(raw));
  const model_result = ok
    ? Number.isInteger(result) ? { ok: true, value: result } : null
    : { ok: false, value: 0 };
  const observed = isDiscount
    ? `applyDiscount(${v.amount}, ${v.percent}) -> ${ok ? result : result?.message}`
    : `parsePriority(${JSON.stringify(raw)}) -> ${ok ? result : result?.message}`;
  console.log(JSON.stringify({ case: req.case, model_result, observed }));
}
