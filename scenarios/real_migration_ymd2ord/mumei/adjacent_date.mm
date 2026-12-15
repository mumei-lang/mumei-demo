import "ymd2ord" as ordinal;

atom adjacent_epoch_day(year_a: i64, month_a: i64, day_a: i64, year_b: i64, month_b: i64, day_b: i64) -> i64
  requires: year_a >= 1970 && year_a <= 9999 && month_a >= 1 && month_a <= 12 &&
    year_b >= 1970 && year_b <= 9999 && month_b >= 1 && month_b <= 12 &&
    day_a >= 1 &&
    ((month_a == 1 || month_a == 3 || month_a == 5 || month_a == 7 || month_a == 8 || month_a == 10 || month_a == 12) => day_a <= 31) &&
    ((month_a == 4 || month_a == 6 || month_a == 9 || month_a == 11) => day_a <= 30) &&
    (month_a == 2 => (day_a <= 28 || (day_a == 29 && year_a % 4 == 0 && (year_a % 100 != 0 || year_a % 400 == 0)))) &&
    day_b >= 1 &&
    ((month_b == 1 || month_b == 3 || month_b == 5 || month_b == 7 || month_b == 8 || month_b == 10 || month_b == 12) => day_b <= 31) &&
    ((month_b == 4 || month_b == 6 || month_b == 9 || month_b == 11) => day_b <= 30) &&
    (month_b == 2 => (day_b <= 28 || (day_b == 29 && year_b % 4 == 0 && (year_b % 100 != 0 || year_b % 400 == 0)))) &&
    ((year_b == year_a && month_b == month_a && day_b == day_a + 1) ||
     (year_b == year_a && month_b == month_a + 1 && day_b == 1 &&
       day_a == (if month_a == 2 {
         if year_a % 4 == 0 && (year_a % 100 != 0 || year_a % 400 == 0) { 29 } else { 28 }
       } else if month_a == 4 || month_a == 6 || month_a == 9 || month_a == 11 { 30 } else { 31 })) ||
     (year_b == year_a + 1 && month_a == 12 && day_a == 31 && month_b == 1 && day_b == 1));
  ensures: result == ordinal.ymd2ord_epoch_day(year_a, month_a, day_a) + 1;
  body: {
    ordinal.ymd2ord_epoch_day(year_b, month_b, day_b)
  }
