import "ymd2ord" as ordinal;

atom bool_to_i64(value: bool) -> i64
  ensures: result == (if value { 1 } else { 0 });
  body: {
    if value { 1 } else { 0 }
  }

atom int_like_to_i64(is_bool: bool, int_value: i64, bool_value: bool) -> i64
  ensures: result == (if is_bool { if bool_value { 1 } else { 0 } } else { int_value });
  body: {
    if is_bool { bool_to_i64(bool_value) } else { int_value }
  }

atom ymd2ord_int_like_epoch_day(
  year_is_bool: bool, year_int: i64, year_bool: bool,
  month_is_bool: bool, month_int: i64, month_bool: bool,
  day_is_bool: bool, day_int: i64, day_bool: bool
) -> i64
  requires: (if year_is_bool { if year_bool { 1 } else { 0 } } else { year_int }) >= 1970 &&
    (if year_is_bool { if year_bool { 1 } else { 0 } } else { year_int }) <= 9999 &&
    (if month_is_bool { if month_bool { 1 } else { 0 } } else { month_int }) >= 1 &&
    (if month_is_bool { if month_bool { 1 } else { 0 } } else { month_int }) <= 12 &&
    (if day_is_bool { if day_bool { 1 } else { 0 } } else { day_int }) >= 1 &&
    (((if month_is_bool { if month_bool { 1 } else { 0 } } else { month_int }) == 1 ||
      (if month_is_bool { if month_bool { 1 } else { 0 } } else { month_int }) == 3 ||
      (if month_is_bool { if month_bool { 1 } else { 0 } } else { month_int }) == 5 ||
      (if month_is_bool { if month_bool { 1 } else { 0 } } else { month_int }) == 7 ||
      (if month_is_bool { if month_bool { 1 } else { 0 } } else { month_int }) == 8 ||
      (if month_is_bool { if month_bool { 1 } else { 0 } } else { month_int }) == 10 ||
      (if month_is_bool { if month_bool { 1 } else { 0 } } else { month_int }) == 12) =>
      (if day_is_bool { if day_bool { 1 } else { 0 } } else { day_int }) <= 31) &&
    (((if month_is_bool { if month_bool { 1 } else { 0 } } else { month_int }) == 4 ||
      (if month_is_bool { if month_bool { 1 } else { 0 } } else { month_int }) == 6 ||
      (if month_is_bool { if month_bool { 1 } else { 0 } } else { month_int }) == 9 ||
      (if month_is_bool { if month_bool { 1 } else { 0 } } else { month_int }) == 11) =>
      (if day_is_bool { if day_bool { 1 } else { 0 } } else { day_int }) <= 30) &&
    ((if month_is_bool { if month_bool { 1 } else { 0 } } else { month_int }) == 2 =>
      ((if day_is_bool { if day_bool { 1 } else { 0 } } else { day_int }) <= 28 ||
       ((if day_is_bool { if day_bool { 1 } else { 0 } } else { day_int }) == 29 &&
        (if year_is_bool { if year_bool { 1 } else { 0 } } else { year_int }) % 4 == 0 &&
        ((if year_is_bool { if year_bool { 1 } else { 0 } } else { year_int }) % 100 != 0 ||
         (if year_is_bool { if year_bool { 1 } else { 0 } } else { year_int }) % 400 == 0))));
  ensures: result == ordinal.ymd2ord_epoch_day(
    (if year_is_bool { if year_bool { 1 } else { 0 } } else { year_int }),
    (if month_is_bool { if month_bool { 1 } else { 0 } } else { month_int }),
    (if day_is_bool { if day_bool { 1 } else { 0 } } else { day_int })
  );
  body: {
    let year = int_like_to_i64(year_is_bool, year_int, year_bool);
    let month = int_like_to_i64(month_is_bool, month_int, month_bool);
    let day = int_like_to_i64(day_is_bool, day_int, day_bool);
    ordinal.ymd2ord_epoch_day(year, month, day)
  }
