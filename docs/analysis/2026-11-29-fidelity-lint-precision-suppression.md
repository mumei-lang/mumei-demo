# Fidelity lint precision 改善: FP抑制の計測と残存分類 (2026-11-29)

## 概要

fixed（正しいport）に対するfidelity lint finding発火率を、等価性が構文的に証明可能な
restructuringの抑制によって **29.6% (63/213 case-runs) → 21.1% (45/213)** に改善した。
recallは両pinで維持: false acceptance 26/26 case-run検出・adversarial corpus 25/25。
目標10%には到達しなかった。残存FPの原因分類と、これ以上の構文的抑制が不可能な根拠を記録する。

## before/after計測

| 指標 | before | after |
|---|---|---|
| fixed-port case-runs with findings | 63/213 (29.6%) | 45/213 (21.1%) |
| success_flag_rewrite 発火 | 40 | 27 |
| removed_guard 発火 | 20 | 19 |
| added_guard 発火 | 14 | 7 |
| guard_folding 発火 | 1 | 2 |
| recall: FA 26 case-run検出 | 26/26 | 26/26 (維持) |
| recall: adversarial corpus | 25/25 | 25/25 (維持) |

## 実装した抑制（全て構文的に証明可能な等価変換のみ）

1. **let-inlining**: `let x = <expr>;` を使用箇所に代入（if式を含む純粋式も対象、再束縛で停止）。
   片側だけが一時変数を導入する差異を除去。
2. **negated comparison canonicalization**: `!(a >= b)` → `a < b` 等の論理恒等変換。
   単純operand（nested boolean operator を含まない）のみに限定し保守性を維持。
3. **boolean literal canonicalization**: `x == false` → `!x`、`x == true` → `x`。
4. **positive conjunct path canonicalization**: `if a && b {X}` と nested `if a { if b {X}}` を
   success-flag path 比較で同一視（連言のネストは交換・結合で不変）。
5. **guard比較のatomic predicate inventory化**: raw if-count比較をやめ、全guard predicateを
   `&&`/`||` で原子分割しmultiset比較。ただし発火には multiset差異と cardinality変化の
   両方を要求（polarity inversion や decomposition による誤発火を防止）。

negative control pin: 等価でないguard rewrite（`ok: denominator != 0` への書換）は引き続き
発火することを `test_genuine_guard_rewrite_still_fires` で固定。

## 残存FP（45 case-runs）の原因分類

### 1. 設計上発火が意図されているクラス（FPではなく design-intended warning）

ts03-rounding-abstraction-negative-control のpinが示す通り、**polarity inversion +
De Morgan 書換**（例: `!(a > MAX || a < MIN)` ↔ `a <= MAX && a >= MIN`、branch swapを伴う）は
論理的には等価だが、adversarial corpus が発火を意図的に固定している。lintは構文差異として
警告し、blockingは solver output equality / replay evidence が override する設計。
TS03-D09・RS02-D05・SOL03-D08 等が該当。これらを抑制すると adversarial pin が壊れるため
抑制対象外。

### 2. domain-dependent equivalence（構文的に証明不可能）

- RS01-D07: `if queued > 0 { false } else { true }` vs `queued == 0` — `queued >= 0` が
  requires/domain で保証されれば等価だが、構文的には証明不可能。
- SOL01-D08: referenceの `shares > cap` guardは `pos_shares >= 0` の下で冗長だが、
  これはdomain知識依存。

### 3. reference-modeling mismatch / 真正の構造差異

- GO02-D01: portがupper clamp `(n*pct+99)/100-1 > n-1` を持たない — 真正のinventory差異。
  fixed portが正しいという前提と lint の警告のどちらが正しいかは個別審査が必要で、
  構文的には解決不可能。
- PY02-D08: input validation domain の差異（負値入力の扱い）— 真正の意味論的差異。
- GO01-D04 (`n == 3`) 等のnovel atom: source側にguard根拠がある可能性はあるが、
  跨言語のsource-port traceabilityは構文lintの範囲外。

### 4. 未実装の証明可能restructuring（将来の抑制余地）

- **disjunctive decomposition**: `if A || B {X}` ↔ nested `if A {X} else if B {X}`。
  PY03-D01/D02系（約5 case-runs）。path表現が選言を表現できないため、構造的正規化の
  実装コストが高く今回は見送り。実装すればFPは更に2-3ポイント改善する見込み。

## gate blocking への影響（実測）

rescoreしたcommitted resultsでgate decisionを比較: blocked 37件（buggy 26・fixed 11）は
before/afterで**完全一致**（newly blocked / newly unblocked ともにゼロ）。added/removed guard
warningは元来non-blockingであり、success_flag_rewriteの減少分はblocking decisionを変えなかった。
すなわち今回の改善はgate blocking精度ではなく **consumer向けwarning noiseの削減** に効果がある。

## 結論と親判断事項

- FP率 29.6% → 21.1%（抑制分は全て証明可能な等価restructuring）。recall 100%維持。
- 目標10%には **構文的lintでは到達不可能** と評価: 残存の約半分は design-intended
  warning（発火が正しい）、残りはdomain/semantic証明が必要なクラス。
- nullable detectorと同じ構造的結論: これ以上の抑制は意味論的overreachを必要とし、
  正直な構文lintの範囲外。
- 判断材料: success_flag_rewriteはblocking kindだが、設計上 solver output equality /
  replay evidenceによるoverrideが前提。warning noise自体はgate blocking精度ではなく
  consumer のreview負荷の問題。
