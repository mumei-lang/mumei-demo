atom clamp_int(x: i64, lo: i64, hi: i64) -> i64
    requires: lo >= 0 && hi >= lo && hi <= 1000 && x >= 0 && x <= 2000;
    ensures: result >= lo && ((x >= lo && x <= hi) => result == x);
    body: {
        if x < lo { lo } else { if x > hi { hi + 1 } else { x } }
    }
