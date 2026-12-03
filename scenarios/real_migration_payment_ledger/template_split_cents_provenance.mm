atom split_cents(amount_cents: i64, recipient_count: i64) -> i64
  requires: amount_cents >= 0 && recipient_count > 0;
  ensures: result >= 0 && result <= amount_cents && result * recipient_count <= amount_cents && amount_cents - result * recipient_count >= 0 && amount_cents - result * recipient_count < recipient_count;
  body: amount_cents / recipient_count
