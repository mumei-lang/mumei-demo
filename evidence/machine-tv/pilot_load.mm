atom pilot_load(arr: [i64]) -> i64
    requires: len(arr) >= 1;
    ensures: result == arr[0];
    body: arr[0]
