atom inclusive_window(value: i64, lo: i64, hi: i64) -> bool
  requires: lo <= hi;
  ensures: result == (value >= lo && value <= hi);
  body: value >= lo && value <= hi;
