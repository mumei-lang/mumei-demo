effect File;
effect Network;

atom adjust(n: i64) -> i64
  ensures: result >= n;
  body: n;

atom validate(n: i64) -> i64
  ensures: false;
  body: n;

trusted atom store(n: i64) -> i64
  effects: [File, Network];
  ensures: result == n;
  body: n;
