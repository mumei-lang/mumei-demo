atom days_to_weeks(days: i64) -> i64
  requires: (true) && (days >= -1000000 && days <= 1000000);
  ensures: (days >= 0 => result == days / 7) && (days < 0 && days % 7 == 0 => result == days / 7) && (days < 0 && days % 7 != 0 => result == days / 7 - 1);
  effects: [];
  body: if days < 0 { 0 - ((0 - days + 6) / 7) } else { days / 7 };
