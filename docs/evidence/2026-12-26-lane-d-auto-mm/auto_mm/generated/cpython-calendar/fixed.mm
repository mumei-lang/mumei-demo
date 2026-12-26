atom formatweekday(day: i64, width: i64) -> i64
    requires: day >= -7 && day < 7;
    ensures: true;
    body: {
        day
    };