atom setWithdrawFeeBps(sender_is_owner: bool, origin_is_owner: bool, bps: i64, max_fee: i64, current: i64, native_max_fee: bool) -> i64
    requires: max_fee >= 0;
    ensures: (sender_is_owner == false => result == current) && ((sender_is_owner && native_max_fee && bps <= max_fee) => result == bps);
    body: {
        if sender_is_owner && bps <= max_fee { bps } else { current }
    }
