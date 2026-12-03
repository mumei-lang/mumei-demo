atom is_leap_year(year: i64) -> i64
  requires: year >= 1970 && year <= 9999;
  ensures: (result == 0 || result == 1) &&
    ((year % 4 == 0 && (year % 100 != 0 || year % 400 == 0)) => result == 1) &&
    ((year % 4 != 0 || (year % 100 == 0 && year % 400 != 0)) => result == 0);
  body: {
    if year % 4 == 0 && (year % 100 != 0 || year % 400 == 0) { 1 } else { 0 }
  }

atom days_before_month(month: i64) -> i64
  requires: month >= 1 && month <= 12;
  ensures: result == (if month == 1 { 0 } else if month == 2 { 31 } else if month == 3 { 59 } else if month == 4 { 90 } else if month == 5 { 120 } else if month == 6 { 151 } else if month == 7 { 181 } else if month == 8 { 212 } else if month == 9 { 243 } else if month == 10 { 273 } else if month == 11 { 304 } else { 334 });
  body: {
    if month == 1 { 0 } else if month == 2 { 31 } else if month == 3 { 59 } else if month == 4 { 90 } else if month == 5 { 120 } else if month == 6 { 151 } else if month == 7 { 181 } else if month == 8 { 212 } else if month == 9 { 243 } else if month == 10 { 273 } else if month == 11 { 304 } else { 334 }
  }

atom ymd2ord_epoch_day(year: i64, month: i64, day: i64) -> i64
  requires: year >= 1970 && year <= 9999 && month >= 1 && month <= 12 && day >= 1 &&
    ((month == 1 || month == 3 || month == 5 || month == 7 || month == 8 || month == 10 || month == 12) => day <= 31) &&
    ((month == 4 || month == 6 || month == 9 || month == 11) => day <= 30) &&
    (month == 2 => (day <= 28 || (day == 29 && year % 4 == 0 && (year % 100 != 0 || year % 400 == 0))));
  ensures: result == (year - 1) * 365 + (year - 1) / 4 - (year - 1) / 100 + (year - 1) / 400 + 1 - 719163 +
    (if month == 1 { 0 } else if month == 2 { 31 } else if month == 3 { 59 } else if month == 4 { 90 } else if month == 5 { 120 } else if month == 6 { 151 } else if month == 7 { 181 } else if month == 8 { 212 } else if month == 9 { 243 } else if month == 10 { 273 } else if month == 11 { 304 } else { 334 }) +
    (if month > 2 && year % 4 == 0 && (year % 100 != 0 || year % 400 == 0) { 1 } else { 0 }) + day - 1;
  body: {
    let y = year - 1;
    let days_before_year = y * 365 + y / 4 - y / 100 + y / 400 + 1 - 719163;
    let before_month = if month == 1 { 0 } else if month == 2 { 31 } else if month == 3 { 59 } else if month == 4 { 90 } else if month == 5 { 120 } else if month == 6 { 151 } else if month == 7 { 181 } else if month == 8 { 212 } else if month == 9 { 243 } else if month == 10 { 273 } else if month == 11 { 304 } else { 334 };
    let leap_day = if month > 2 && year % 4 == 0 && (year % 100 != 0 || year % 400 == 0) { 1 } else { 0 };
    days_before_year + before_month + leap_day + day - 1
  }
