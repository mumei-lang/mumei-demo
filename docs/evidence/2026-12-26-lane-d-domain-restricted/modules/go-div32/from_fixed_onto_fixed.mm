atom div32_overflow(hi: i64, y: i64) -> i64
  requires: (true) && (hi >= 0 && hi <= 4294967295 && y > 0 && y <= 4294967295);
  ensures: true;
  effects: [];
  body: if y != 0 && y <= hi { 1 } else { 0 };
