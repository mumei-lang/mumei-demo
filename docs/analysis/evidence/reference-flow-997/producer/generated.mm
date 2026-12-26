atom mayDebit(balance: i64, amount: i64) -> bool
  requires: true;
  ensures: true;
  body: amount > 0 && amount <= balance;
