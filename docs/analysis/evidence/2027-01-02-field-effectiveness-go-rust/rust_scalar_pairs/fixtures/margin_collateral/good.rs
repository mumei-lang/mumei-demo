pub fn margin_collateral(collateral: i64, exposure: i64) -> bool {
    exposure <= i64::MAX / 2
        && collateral > 0 && exposure > 0 && collateral >= exposure * 2
}
