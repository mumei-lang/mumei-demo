atom div32_overflow(hi: i64, y: i64) -> i64
  requires: true;
  ensures: true;
  effects: [];
  body: if y != 0 && y <= hi { 1 } else { 0 };
