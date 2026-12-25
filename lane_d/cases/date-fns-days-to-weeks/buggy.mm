atom days_to_weeks(days: i64) -> i64
  requires: days >= -1000000 && days <= 1000000;
  ensures: (days >= 0 && result * 7 <= days && days < result * 7 + 7) || (days < 0 && result * 7 >= days && days > result * 7 - 7);
  effects: [];
  body: if days < 0 { 0 - ((0 - days + 6) / 7) } else { days / 7 };
