pub fn fee_within_cap(fee: i64, cap: i64) -> bool {
    fee >= 0 && cap >= 0 && fee <= cap
}
