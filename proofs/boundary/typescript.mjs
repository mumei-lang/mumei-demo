import { createInterface } from "node:readline";
import { pathToFileURL } from "node:url";
import path from "node:path";

const tree = process.argv[2];
const board = await import(pathToFileURL(path.join(tree, "board.ts")).href);
const thrown = (fn) => { try { return [true, fn()]; } catch (error) { return [false, error]; } };

for await (const line of createInterface({ input: process.stdin })) {
  if (!line.trim()) continue;
  const req = JSON.parse(line);
  const v = req.values;
  const raw = v.missing ? undefined : v.numeric ? v.value : "not-a-number";
  const [ok, result] = thrown(() => board.parsePriority(raw));
  const model_result = ok
    ? Number.isInteger(result) ? { ok: true, value: result } : null
    : { ok: false, value: 0 };
  const observed = `parsePriority(${JSON.stringify(raw)}) -> ${ok ? result : result?.message}`;
  console.log(JSON.stringify({ case: req.case, model_result, observed }));
}
