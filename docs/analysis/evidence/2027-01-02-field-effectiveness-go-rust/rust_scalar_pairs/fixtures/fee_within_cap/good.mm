atom fee_within_cap(fee: i64, cap: i64) -> bool
  requires: true;
  ensures: result == (fee >= 0 && cap >= 0 && fee <= cap);
  body: fee >= 0 && cap >= 0 && fee <= cap;
