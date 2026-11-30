atom notifyRewardAmount(is_owner: bool, duration: i64, reward_funded: bool, rate_positive: bool) -> bool
    requires: duration >= 0;
    ensures: (is_owner == false => result == false) && (((is_owner && duration > 0 && reward_funded && rate_positive) => result) && ((is_owner && duration <= 0) => result == false));
    body: {
        if is_owner == false { false } else { duration > 0 }
    }
