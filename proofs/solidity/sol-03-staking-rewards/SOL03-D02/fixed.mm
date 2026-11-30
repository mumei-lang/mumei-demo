struct Parsed {
    ok: bool,
    value: i64,
}

atom earned(rpt: i64, paid: i64, bal: i64, rewards: i64) -> Parsed
    requires: rpt >= 0 && paid >= 0 && bal >= 0 && rewards >= 0;
    ensures: ((result.ok => result.value >= rewards) && (rpt >= paid => result.ok)) && (result.ok => result.value == rewards + bal * (rpt - paid) / 1000000000000000000);
    body: {
        if rpt < paid { Parsed { ok: false, value: 0 } } else { Parsed { ok: true, value: rewards + bal * (rpt - paid) / 1000000000000000000 } }
    }
