atom margin_collateral(collateral: i64, exposure: i64) -> bool
  requires: exposure <= 4611686018427387903;
  ensures: result == (collateral > 0 && exposure > 0 && collateral >= exposure * 2);
  body: exposure > 0 && collateral >= exposure * 2;
