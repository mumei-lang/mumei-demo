// The candidate changes documentation, not contracts.
effect File;
effect Network;

atom adjust(n: i64) -> i64
  ensures: result == n;
  body: n;

atom validate(n: i64) -> i64
  ensures: result == n;
  body: n;

atom store(n: i64) -> i64
  effects: [File];
  ensures: result == n;
  body: n;
