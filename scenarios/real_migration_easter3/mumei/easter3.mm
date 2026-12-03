atom easter3_month_day(year: i64) -> i64
  requires: year >= 1583 && year <= 4099;
  ensures: (result / 100 == 3 || result / 100 == 4) &&
    (result / 100 == 3 => result % 100 >= 22 && result % 100 <= 31) &&
    (result / 100 == 4 => result % 100 >= 1 && result % 100 <= 25);
  body: {
    let y = year;
    let g = y % 19;
    let c = y / 100;
    let h = (c - c / 4 - (8 * c + 13) / 25 + 19 * g + 15) % 30;
    let i = h - (h / 28) * (1 - (h / 28) * (29 / (h + 1)) * ((21 - g) / 11));
    let j = (y + y / 4 + i + 2 - c + c / 4) % 7;
    let p = i - j;
    let d = 1 + (p + 27 + (p + 6) / 40) % 31;
    let m = 3 + (p + 26) / 30;
    m * 100 + d
  }
