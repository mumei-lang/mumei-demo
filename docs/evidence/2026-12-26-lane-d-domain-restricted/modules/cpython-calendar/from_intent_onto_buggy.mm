atom weekday_name_table(width: i64, mon: i64, tue: i64, wed: i64, thu: i64, fri: i64, sat: i64, sun: i64) -> i64
  requires: (mon >= 0 && tue >= 0 && wed >= 0 && thu >= 0 && fri >= 0 && sat >= 0 && sun >= 0) && (mon >= 0 && tue >= 0 && wed >= 0 && thu >= 0 && fri >= 0 && sat >= 0 && sun >= 0);
  ensures: (width >= 9 => result == 1) && (width < 9 => result == 0) && (result == 0 || result == 1);
  effects: [];
  body: if width >= 9 { 1 } else { 0 };
