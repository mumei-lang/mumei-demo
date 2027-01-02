atom mayDebit(balance: i64, amount: i64) -> bool
  requires: true;
  ensures: result == (amount > 0 && amount <= balance);
  body: amount > 0 && amount <= balance;
