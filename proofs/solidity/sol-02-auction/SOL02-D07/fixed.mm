atom init(sender_is_deployer: bool, initialized: bool, seller_valid: bool, duration_valid: bool, increment_valid: bool) -> bool
    requires: true;
    ensures: (sender_is_deployer == false => result == false) && (((sender_is_deployer && initialized == false && seller_valid && duration_valid && increment_valid) => result) && ((sender_is_deployer && initialized) => result == false));
    body: {
        if sender_is_deployer == false { false } else { initialized == false }
    }
