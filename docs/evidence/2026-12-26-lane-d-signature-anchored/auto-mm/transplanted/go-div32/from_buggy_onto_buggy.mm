atom div32_overflow(hi: i64, y: i64) -> i64
  requires: true;
  ensures: (result == 1 && hi >= y) || (result == 0 && hi < y);
  effects: [];
  body: 0;
