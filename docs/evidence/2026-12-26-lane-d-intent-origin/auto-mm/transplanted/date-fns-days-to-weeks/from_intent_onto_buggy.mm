atom days_to_weeks(days: i64) -> i64
  requires: true;
  ensures: 7 * result <= days && days < 7 * result + 7;
  effects: [];
  body: if days < 0 { 0 - ((0 - days + 6) / 7) } else { days / 7 };
