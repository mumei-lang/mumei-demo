extern "C" {
    fn abort() -> void
        requires: true;
        ensures: true;
}

atom immediate_abort(x: i64) -> i64
    requires: x >= 0 && x < 100;
    ensures: result == x + 1;
    cover "positive": x > 0;
    body: {
        abort();
        x + 1
    };
