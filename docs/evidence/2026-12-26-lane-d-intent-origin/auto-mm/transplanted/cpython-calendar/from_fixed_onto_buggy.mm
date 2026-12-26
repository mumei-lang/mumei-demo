atom weekday_name_table(width: i64, mon: i64, tue: i64, wed: i64, thu: i64, fri: i64, sat: i64, sun: i64) -> i64
  requires: true;
  ensures: true;
  effects: [];
  body: if width >= 9 { 1 } else { 0 };
