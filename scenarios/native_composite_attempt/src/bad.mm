struct Readings { items: [i64] }
atom total(r: Readings) -> i64 requires: true; ensures: result >= 0; body: { 0 };
atom main() -> i64 requires: true; ensures: result == 1; body: { 1 };
