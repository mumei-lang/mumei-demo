atom split_cents(amount_cents: i64, recipient_count: i64) -> i64
  requires: amount_cents >= 0 && recipient_count > 0 && amount_cents <= 1000000000;
  ensures: result >= 0 && result <= amount_cents &&
    result * recipient_count <= amount_cents &&
    amount_cents - result * recipient_count >= 0 &&
    amount_cents - result * recipient_count < recipient_count;
  body: {
    amount_cents / recipient_count
  }

atom fee_cents(amount_cents: i64, basis_points: i64) -> i64
  requires: amount_cents >= 0 && basis_points >= 0 && basis_points <= 10000 && amount_cents <= 1000000000;
  ensures: result >= 0 && result <= amount_cents &&
    result * 10000 <= amount_cents * basis_points &&
    amount_cents * basis_points - result * 10000 >= 0 &&
    amount_cents * basis_points - result * 10000 < 10000;
  body: {
    amount_cents * basis_points / 10000
  }

atom transfer_conservation_residual(source_before: i64, dest_before: i64, amount_cents: i64) -> i64
  requires: amount_cents >= 0 && source_before >= amount_cents &&
    source_before >= 0 && dest_before >= 0 && source_before + dest_before <= 1000000000;
  ensures: result == 0;
  body: {
    (source_before - amount_cents) + (dest_before + amount_cents) - (source_before + dest_before)
  }

atom new_source_balance(source_before: i64, amount_cents: i64) -> i64
  requires: amount_cents >= 0 && source_before >= amount_cents && source_before <= 1000000000;
  ensures: result == source_before - amount_cents && result >= 0;
  body: {
    source_before - amount_cents
  }

atom payout_remainder_cents(amount_cents: i64, recipient_count: i64, basis_points: i64) -> i64
  requires: amount_cents >= 0 && recipient_count > 0 && basis_points >= 0 && basis_points <= 10000 && amount_cents <= 1000000000;
  ensures: result >= 0 && result < recipient_count &&
    result + (amount_cents - amount_cents * basis_points / 10000) / recipient_count * recipient_count + amount_cents * basis_points / 10000 == amount_cents;
  body: {
    (amount_cents - amount_cents * basis_points / 10000) - (amount_cents - amount_cents * basis_points / 10000) / recipient_count * recipient_count
  }
