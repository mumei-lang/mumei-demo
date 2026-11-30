atom cancelBid(is_highest: bool, amount: i64, auction_active: bool) -> bool
    requires: amount >= 0;
    ensures: (is_highest == true => result == false) && (((is_highest == false && auction_active && amount > 0) => result) && ((is_highest == false && amount <= 0) => result == false));
    body: {
        if is_highest { false } else { amount > 0 }
    }
