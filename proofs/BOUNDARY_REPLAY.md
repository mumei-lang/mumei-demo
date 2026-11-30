# Native boundary replay

For each pinned input, a free result checks whether the contract constrains the result; if constrained, the native fixed result is checked against the contract.

| Case | Input | Native fixed observation | Model result | Free-result check | Native-result check | Classification |
|---|---|---|---:|---|---|---|
| `GO01-D02` | `exact_int32_max` | `POST /restock -> 200` | {"ok":true,"reserved":0,"stock":2147483647} | refuted (failed) | proven (success) | **admits** |
| `GO01-D02` | `invalid_request` | `POST /restock -> 400` | {"ok":false,"reserved":0,"stock":100} | refuted (failed) | proven (success) | **admits** |
| `GO01-D02` | `missing_sku` | `POST /restock -> 404` | {"ok":false,"reserved":0,"stock":100} | refuted (failed) | proven (success) | **admits** |
| `GO01-D02` | `zero_packs` | `POST /restock -> 400` | {"ok":false,"reserved":0,"stock":100} | refuted (failed) | proven (success) | **admits** |
| `GO01-D02` | `zero_per_pack` | `POST /restock -> 400` | {"ok":false,"reserved":0,"stock":100} | refuted (failed) | proven (success) | **admits** |
| `GO01-D02` | `one_above_int32_max` | `POST /restock -> 409` | {"ok":false,"reserved":0,"stock":2147483647} | refuted (failed) | proven (success) | **admits** |
| `GO01-D03` | `ordinary_success` | `POST /release -> 200` | {"ok":true,"reserved":2,"stock":103} | refuted (failed) | proven (success) | **admits** |
| `GO01-D03` | `stock_wraps_int32` | `POST /release -> 200` | {"ok":true,"reserved":0,"stock":-2147483648} | refuted (failed) | proven (success) | **admits** |
| `GO01-D03` | `nonwrapping_int32_max_edge` | `POST /release -> 200` | {"ok":true,"reserved":0,"stock":2147483647} | refuted (failed) | proven (success) | **admits** |
| `GO01-D03` | `invalid_request` | `POST /release -> 400` | {"ok":false,"reserved":5,"stock":1} | refuted (failed) | proven (success) | **admits** |
| `GO01-D03` | `missing_sku` | `POST /release -> 404` | {"ok":false,"reserved":5,"stock":1} | refuted (failed) | proven (success) | **admits** |
| `GO01-D03` | `zero_qty` | `POST /release -> 400` | {"ok":false,"reserved":1,"stock":1} | refuted (failed) | proven (success) | **admits** |
| `GO01-D03` | `reserved_one_below_qty` | `POST /release -> 409` | {"ok":false,"reserved":1,"stock":1} | refuted (failed) | proven (success) | **admits** |
| `GO01-D03` | `qty_above_int32` | `POST /release -> 400` | {"ok":false,"reserved":2147483647,"stock":1} | refuted (failed) | proven (success) | **admits** |
| `GO01-D07` | `nolimit` | `GET /report -> 200, 5 rows` | {"ok":true,"value":5} | refuted (failed) | proven (success) | **admits** |
| `GO01-D07` | `negative` | `GET /report?limit=-1 -> 400` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `GO01-D07` | `zero` | `GET /report?limit=0 -> 200, 0 rows` | {"ok":true,"value":0} | refuted (failed) | proven (success) | **admits** |
| `GO01-D07` | `one` | `GET /report?limit=1 -> 200, 1 rows` | {"ok":true,"value":1} | refuted (failed) | proven (success) | **admits** |
| `GO01-D07` | `equal` | `GET /report?limit=5 -> 200, 5 rows` | {"ok":true,"value":5} | refuted (failed) | proven (success) | **admits** |
| `GO01-D07` | `large` | `GET /report?limit=6 -> 200, 5 rows` | {"ok":true,"value":5} | refuted (failed) | proven (success) | **admits** |
| `GO02-D01` | `zero_percent` | `percentileAt(n=4, pct=0) -> 0` | 0 | refuted (failed) | proven (success) | **admits** |
| `GO02-D01` | `half_nonintegral_position` | `percentileAt(n=3, pct=50) -> 1` | 1 | refuted (failed) | proven (success) | **admits** |
| `GO02-D01` | `half_exact_position` | `percentileAt(n=4, pct=50) -> 1` | 1 | refuted (failed) | proven (success) | **admits** |
| `GO02-D01` | `hundred_percent` | `percentileAt(n=4, pct=100) -> 3` | 3 | refuted (failed) | proven (success) | **admits** |
| `GO02-D01` | `wrap_safe_max_n` | `percentileAt virtual sorted sample (n=92233720368547757, pct=100) -> 92233720368547756` | 92233720368547756 | refuted (failed) | proven (success) | **admits** |
| `GO02-D01` | `wrap_one_over_n` | `percentileAt virtual sorted sample (n=92233720368547758, pct=100) -> 92233720368547757` | 92233720368547757 | proven (success) | not needed | **unconstrained** |
| `GO02-D03` | `negative` | `run rejected negative -top` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `GO02-D03` | `zero` | `formatSummary(top=0) -> 0 paths` | {"ok":true,"value":0} | refuted (failed) | proven (success) | **admits** |
| `GO02-D03` | `one` | `formatSummary(top=1) -> 1 paths` | {"ok":true,"value":1} | refuted (failed) | proven (success) | **admits** |
| `GO02-D03` | `equal` | `formatSummary(top=3) -> 3 paths` | {"ok":true,"value":3} | refuted (failed) | proven (success) | **admits** |
| `GO02-D03` | `large` | `formatSummary(top=4) -> 3 paths` | {"ok":true,"value":3} | refuted (failed) | proven (success) | **admits** |
| `PY01-D08` | `n1` | `subcategory('p7') -> 'p7'` | "p7" | refuted (failed) | proven (success) | **admits** |
| `PY01-D08` | `n2` | `subcategory('p1:p2') -> 'p2'` | "p2" | refuted (failed) | proven (success) | **admits** |
| `PY01-D08` | `n3` | `subcategory('p1:p2:p3') -> 'p2:p3'` | "p2:p3" | refuted (failed) | proven (success) | **admits** |
| `PY01-D08` | `empty_suffix` | `subcategory('p1:') -> ''` | "" | refuted (failed) | proven (success) | **admits** |
| `PY02-D05` | `first_day_overtime` | `overtime_minutes([10, 5, 8], 5) -> 8` | 8 | refuted (failed) | proven (success) | **admits** |
| `PY02-D05` | `at_threshold` | `overtime_minutes([5, 6, 5], 5) -> 1` | 1 | refuted (failed) | proven (success) | **admits** |
| `PY02-D05` | `negative_minute` | `overtime_minutes([-4, 5, 7], 5) -> 2` | 2 | refuted (failed) | proven (success) | **admits** |
| `PY02-D08` | `zero_duration` | `parse_duration('0h0m') rejected: duration must be positive: '0h0m'` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `PY02-D08` | `negative_hours_zero_minutes` | `parse_duration('-1h0m') rejected: unrecognised duration: '-1h0m'` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `PY02-D08` | `one_minute` | `parse_duration('0h1m') -> 1` | {"ok":true,"value":1} | refuted (failed) | proven (success) | **admits** |
| `PY02-D08` | `one_hour` | `parse_duration('1h0m') -> 60` | {"ok":true,"value":60} | refuted (failed) | proven (success) | **admits** |
| `PY02-D08` | `maximum_tokens` | `parse_duration('9999h99999m') -> 699939` | {"ok":true,"value":699939} | refuted (failed) | proven (success) | **admits** |
| `PY02-D08` | `hour_token_too_wide` | `parse_duration('10000h0m') rejected: unrecognised duration: '10000h0m'` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `PY02-D08` | `minute_token_too_wide` | `parse_duration('0h100000m') rejected: unrecognised duration: '0h100000m'` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `PY03-D01` | `negative_amount` | `transfer(src=1000, dst=500, amount=-1) -> {'ok': False, 'src': 1000, 'dst': 500, 'house': 100}: ValueError` | {"ok":false,"src":1000,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D01` | `zero_amount` | `transfer(src=1000, dst=500, amount=0) -> {'ok': False, 'src': 1000, 'dst': 500, 'house': 100}: ValueError` | {"ok":false,"src":1000,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D01` | `one_cent` | `transfer(src=1000, dst=500, amount=1) -> {'ok': True, 'src': 974, 'dst': 501, 'house': 125}` | {"ok":true,"src":974,"dst":501,"house":125} | refuted (failed) | proven (success) | **admits** |
| `PY03-D01` | `destination_missing` | `transfer(src=1000, dst=500, amount=100) -> {'ok': False, 'src': 1000, 'dst': 500, 'house': 100}: KeyError` | {"ok":false,"src":1000,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D01` | `destination_closed` | `transfer(src=1000, dst=500, amount=100) -> {'ok': False, 'src': 1000, 'dst': 500, 'house': 100}: ValueError` | {"ok":false,"src":1000,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D01` | `source_closed` | `transfer(src=1000, dst=500, amount=100) -> {'ok': False, 'src': 1000, 'dst': 500, 'house': 100}: ValueError` | {"ok":false,"src":1000,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D01` | `same_account` | `transfer(src=1000, dst=1000, amount=100) -> {'ok': False, 'src': 1000, 'dst': 1000, 'house': 100}: ValueError` | {"ok":false,"src":1000,"dst":1000,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D01` | `exact_fee_edge` | `transfer(src=125, dst=500, amount=100) -> {'ok': True, 'src': 0, 'dst': 600, 'house': 125}` | {"ok":true,"src":0,"dst":600,"house":125} | refuted (failed) | proven (success) | **admits** |
| `PY03-D01` | `one_cent_short` | `transfer(src=124, dst=500, amount=100) -> {'ok': False, 'src': 124, 'dst': 500, 'house': 100}: InsufficientFunds` | {"ok":false,"src":124,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D01` | `large_balance` | `transfer(src=10000, dst=5000, amount=1000) -> {'ok': True, 'src': 8975, 'dst': 6000, 'house': 1025}` | {"ok":true,"src":8975,"dst":6000,"house":1025} | refuted (failed) | proven (success) | **admits** |
| `PY03-D02` | `negative_amount` | `transfer(src=1000, dst=500, amount=-1) -> {'ok': False, 'src': 1000, 'dst': 500, 'house': 100}: ValueError` | {"ok":false,"src":1000,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D02` | `zero_amount` | `transfer(src=1000, dst=500, amount=0) -> {'ok': False, 'src': 1000, 'dst': 500, 'house': 100}: ValueError` | {"ok":false,"src":1000,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D02` | `one_cent` | `transfer(src=1000, dst=500, amount=1) -> {'ok': True, 'src': 974, 'dst': 501, 'house': 125}` | {"ok":true,"src":974,"dst":501,"house":125} | refuted (failed) | proven (success) | **admits** |
| `PY03-D02` | `destination_missing` | `transfer(src=1000, dst=500, amount=100) -> {'ok': False, 'src': 1000, 'dst': 500, 'house': 100}: KeyError` | {"ok":false,"src":1000,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D02` | `destination_closed` | `transfer(src=1000, dst=500, amount=100) -> {'ok': False, 'src': 1000, 'dst': 500, 'house': 100}: ValueError` | {"ok":false,"src":1000,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D02` | `source_closed` | `transfer(src=1000, dst=500, amount=100) -> {'ok': False, 'src': 1000, 'dst': 500, 'house': 100}: ValueError` | {"ok":false,"src":1000,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D02` | `same_account` | `transfer(src=1000, dst=1000, amount=100) -> {'ok': False, 'src': 1000, 'dst': 1000, 'house': 100}: ValueError` | {"ok":false,"src":1000,"dst":1000,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D02` | `exact_fee_edge` | `transfer(src=125, dst=500, amount=100) -> {'ok': True, 'src': 0, 'dst': 600, 'house': 125}` | {"ok":true,"src":0,"dst":600,"house":125} | refuted (failed) | proven (success) | **admits** |
| `PY03-D02` | `one_cent_short` | `transfer(src=124, dst=500, amount=100) -> {'ok': False, 'src': 124, 'dst': 500, 'house': 100}: InsufficientFunds` | {"ok":false,"src":124,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D02` | `large_balance` | `transfer(src=10000, dst=5000, amount=1000) -> {'ok': True, 'src': 8975, 'dst': 6000, 'house': 1025}` | {"ok":true,"src":8975,"dst":6000,"house":1025} | refuted (failed) | proven (success) | **admits** |
| `PY03-D05` | `zero_offset_zero_limit` | `page(n=3, offset=0, limit=0) -> []` | {"ok":true,"start":0} | refuted (failed) | proven (success) | **admits** |
| `PY03-D05` | `offset_zero_limit_one` | `page(n=3, offset=0, limit=1) -> [0]` | {"ok":true,"start":0} | refuted (failed) | proven (success) | **admits** |
| `PY03-D05` | `offset_at_end` | `page(n=3, offset=3, limit=1) -> []` | {"ok":true,"start":3} | refuted (failed) | proven (success) | **admits** |
| `PY03-D05` | `offset_past_end` | `page(n=3, offset=4, limit=1) -> []` | {"ok":true,"start":3} | refuted (failed) | proven (success) | **admits** |
| `PY03-D05` | `very_large_offset_and_limit` | `page(n=3, offset=9223372036854775807, limit=9223372036854775807) -> []` | {"ok":true,"start":3} | refuted (failed) | proven (success) | **admits** |
| `PY03-D05` | `negative_limit_rejected` | `page(n=3, offset=0, limit=-1) rejected: offset and limit must be non-negative` | {"ok":false,"start":0} | refuted (failed) | proven (success) | **admits** |
| `PY03-D06` | `negative_amount` | `transfer(src=1000, dst=500, amount=-1) -> {'ok': False, 'src': 1000, 'dst': 500, 'house': 100}: ValueError` | {"ok":false,"src":1000,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D06` | `zero_amount` | `transfer(src=1000, dst=500, amount=0) -> {'ok': False, 'src': 1000, 'dst': 500, 'house': 100}: ValueError` | {"ok":false,"src":1000,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D06` | `one_cent` | `transfer(src=1000, dst=500, amount=1) -> {'ok': True, 'src': 974, 'dst': 501, 'house': 125}` | {"ok":true,"src":974,"dst":501,"house":125} | refuted (failed) | proven (success) | **admits** |
| `PY03-D06` | `destination_missing` | `transfer(src=1000, dst=500, amount=100) -> {'ok': False, 'src': 1000, 'dst': 500, 'house': 100}: KeyError` | {"ok":false,"src":1000,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D06` | `destination_closed` | `transfer(src=1000, dst=500, amount=100) -> {'ok': False, 'src': 1000, 'dst': 500, 'house': 100}: ValueError` | {"ok":false,"src":1000,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D06` | `source_closed` | `transfer(src=1000, dst=500, amount=100) -> {'ok': False, 'src': 1000, 'dst': 500, 'house': 100}: ValueError` | {"ok":false,"src":1000,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D06` | `same_account` | `transfer(src=1000, dst=1000, amount=100) -> {'ok': False, 'src': 1000, 'dst': 1000, 'house': 100}: ValueError` | {"ok":false,"src":1000,"dst":1000,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D06` | `exact_fee_edge` | `transfer(src=125, dst=500, amount=100) -> {'ok': True, 'src': 0, 'dst': 600, 'house': 125}` | {"ok":true,"src":0,"dst":600,"house":125} | refuted (failed) | proven (success) | **admits** |
| `PY03-D06` | `one_cent_short` | `transfer(src=124, dst=500, amount=100) -> {'ok': False, 'src': 124, 'dst': 500, 'house': 100}: InsufficientFunds` | {"ok":false,"src":124,"dst":500,"house":100} | refuted (failed) | proven (success) | **admits** |
| `PY03-D06` | `large_balance` | `transfer(src=10000, dst=5000, amount=1000) -> {'ok': True, 'src': 8975, 'dst': 6000, 'house': 1025}` | {"ok":true,"src":8975,"dst":6000,"house":1025} | refuted (failed) | proven (success) | **admits** |
| `PY04-D10` | `zero_ttl` | `share_expiry(0, 0) rejected: ttl_seconds must be positive` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `PY04-D10` | `one_second_ttl` | `share_expiry(0, 1) -> 1` | {"ok":true,"value":1} | refuted (failed) | proven (success) | **admits** |
| `PY04-D10` | `positive_ttl_at_i64_max` | `share_expiry(9223372036854775807, 1) -> 9223372036854775808` | {"ok":true,"value":9223372036854775808} | refuted (failed) | proven (success) | **admits** |
| `RS01-D02` | `over` | `remaining_daily_allowance -> 0` | 0 | refuted (failed) | proven (success) | **admits** |
| `RS01-D02` | `equal` | `remaining_daily_allowance -> 0` | 0 | refuted (failed) | proven (success) | **admits** |
| `RS01-D02` | `under` | `remaining_daily_allowance -> 2` | 2 | refuted (failed) | proven (success) | **admits** |
| `RS01-D02` | `zero` | `remaining_daily_allowance -> 0` | 0 | refuted (failed) | proven (success) | **admits** |
| `RS01-D03` | `negative_amount` | `request_transfer(-1) -> Err("transfer amount must be positive"), spent today 0` | {"ok":false,"spent":0} | refuted (failed) | proven (success) | **admits** |
| `RS01-D03` | `zero_amount` | `request_transfer(0) -> Err("transfer amount must be positive"), spent today 0` | {"ok":false,"spent":0} | refuted (failed) | proven (success) | **admits** |
| `RS01-D03` | `one_cent` | `request_transfer(1) -> Ok(()), spent today 1` | {"ok":true,"spent":1} | refuted (failed) | proven (success) | **admits** |
| `RS01-D03` | `balance_exact` | `request_transfer(1) -> Ok(()), spent today 1` | {"ok":true,"spent":1} | refuted (failed) | proven (success) | **admits** |
| `RS01-D03` | `balance_short` | `request_transfer(1) -> Err("insufficient funds"), spent today 0` | {"ok":false,"spent":0} | refuted (failed) | proven (success) | **admits** |
| `RS01-D03` | `limit_exact` | `request_transfer(100) -> Ok(()), spent today 1000` | {"ok":true,"spent":1000} | refuted (failed) | proven (success) | **admits** |
| `RS01-D03` | `limit_exceeded` | `request_transfer(100) -> Err("over daily limit"), spent today 901` | {"ok":false,"spent":901} | refuted (failed) | proven (success) | **admits** |
| `RS01-D03` | `spent_over_limit` | `request_transfer(1) -> Err("over daily limit"), spent today 1001` | {"ok":false,"spent":1001} | refuted (failed) | proven (success) | **admits** |
| `RS01-D03` | `queued_balance` | `request_transfer(100) -> Ok(()), spent today 100` | {"ok":true,"spent":100} | refuted (failed) | proven (success) | **admits** |
| `RS01-D03` | `large_limit` | `request_transfer(100) -> Ok(()), spent today 4000000000100` | {"ok":true,"spent":4000000000100} | refuted (failed) | proven (success) | **admits** |
| `RS01-D06` | `negative_amount` | `request_transfer(-1) -> Err("transfer amount must be positive"), spent today 0` | {"ok":false,"spent":0} | refuted (failed) | proven (success) | **admits** |
| `RS01-D06` | `zero_amount` | `request_transfer(0) -> Err("transfer amount must be positive"), spent today 0` | {"ok":false,"spent":0} | refuted (failed) | proven (success) | **admits** |
| `RS01-D06` | `one_cent` | `request_transfer(1) -> Ok(()), spent today 1` | {"ok":true,"spent":1} | refuted (failed) | proven (success) | **admits** |
| `RS01-D06` | `balance_exact` | `request_transfer(1) -> Ok(()), spent today 1` | {"ok":true,"spent":1} | refuted (failed) | proven (success) | **admits** |
| `RS01-D06` | `balance_short` | `request_transfer(1) -> Err("insufficient funds"), spent today 0` | {"ok":false,"spent":0} | refuted (failed) | proven (success) | **admits** |
| `RS01-D06` | `limit_exact` | `request_transfer(100) -> Ok(()), spent today 1000` | {"ok":true,"spent":1000} | refuted (failed) | proven (success) | **admits** |
| `RS01-D06` | `limit_exceeded` | `request_transfer(100) -> Err("over daily limit"), spent today 901` | {"ok":false,"spent":901} | refuted (failed) | proven (success) | **admits** |
| `RS01-D06` | `spent_over_limit` | `request_transfer(1) -> Err("over daily limit"), spent today 1001` | {"ok":false,"spent":1001} | refuted (failed) | proven (success) | **admits** |
| `RS01-D06` | `queued_balance` | `request_transfer(100) -> Ok(()), spent today 100` | {"ok":true,"spent":100} | refuted (failed) | proven (success) | **admits** |
| `RS01-D06` | `large_limit` | `request_transfer(100) -> Ok(()), spent today 4000000000100` | {"ok":true,"spent":4000000000100} | refuted (failed) | proven (success) | **admits** |
| `RS01-D07` | `existing_account_no_queue` | `close_account -> Ok(()), queued 0` | true | refuted (failed) | proven (success) | **admits** |
| `RS01-D07` | `queued_transfer` | `close_account -> Err("account has queued transfers; settle them first"), queued 1` | false | refuted (failed) | proven (success) | **admits** |
| `RS01-D07` | `missing_account` | `close_account -> Err("no such account"), queued 0` | false | proven (success) | not needed | **unconstrained** |
| `RS01-D12` | `exact_i64_min_result` | `charge_fee(1) -> Ok(()), balance -9223372036854775808` | {"ok":true,"balance":-9223372036854775808} | refuted (failed) | proven (success) | **admits** |
| `RS01-D12` | `exact_i64_min_from_max_fee` | `charge_fee(9223372036854775807) -> Ok(()), balance -9223372036854775808` | {"ok":true,"balance":-9223372036854775808} | refuted (failed) | proven (success) | **admits** |
| `RS01-D12` | `underflow_by_one` | `charge_fee(1) -> Err("balance out of range"), balance -9223372036854775808` | {"ok":false,"balance":-9223372036854775808} | refuted (failed) | proven (success) | **admits** |
| `RS01-D12` | `zero_fee` | `charge_fee(0) -> Err("fee must be positive"), balance 10` | {"ok":false,"balance":10} | refuted (failed) | proven (success) | **admits** |
| `RS01-D12` | `missing_account` | `charge_fee(1) -> Err("no such account"), balance 10` | {"ok":false,"balance":10} | refuted (failed) | proven (success) | **admits** |
| `RS02-D01` | `empty` | `read_request rejected 0 words: malformed request line` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `RS02-D01` | `one_word` | `read_request rejected 1 words: malformed request line` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `RS02-D01` | `two_words` | `read_request accepted 2 words` | {"ok":true,"value":1} | refuted (failed) | proven (success) | **admits** |
| `RS02-D01` | `three_words` | `read_request accepted 3 words` | {"ok":true,"value":1} | refuted (failed) | proven (success) | **admits** |
| `RS02-D05` | `sum_i32_max` | `incr(2147483646, 1) -> 2147483647` | {"ok":true,"value":2147483647} | refuted (failed) | proven (success) | **admits** |
| `RS02-D05` | `sum_i32_min` | `incr(-2147483647, -1) -> -2147483648` | {"ok":true,"value":-2147483648} | refuted (failed) | proven (success) | **admits** |
| `RS02-D05` | `sum_above_i32_max` | `incr(2147483647, 1) rejected overflow` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `RS02-D05` | `sum_below_i32_min` | `incr(-2147483648, -1) rejected overflow` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `RS03-D04` | `product_i32_max` | `scale(2147483647, 1) -> 2147483647` | {"ok":true,"value":2147483647} | refuted (failed) | proven (success) | **admits** |
| `RS03-D04` | `product_i32_min` | `scale(-2147483648, 1) -> -2147483648` | {"ok":true,"value":-2147483648} | refuted (failed) | proven (success) | **admits** |
| `RS03-D04` | `product_i32_min_nontrivial` | `scale(-1073741824, 2) -> -2147483648` | {"ok":true,"value":-2147483648} | refuted (failed) | proven (success) | **admits** |
| `RS03-D04` | `product_above_i32_max` | `scale(1073741824, 2) rejected: scaled value out of i32 range` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `RS03-D04` | `product_below_i32_min` | `scale(-715827883, 3) rejected: scaled value out of i32 range` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `RS03-D04` | `zero_factor` | `scale(2147483647, 0) -> 0` | {"ok":true,"value":0} | refuted (failed) | proven (success) | **admits** |
| `SOL01-D02` | `allowance_and_balance_equal_amount` | `SOL01-D02 -> accepted, value 0` | {"ok":true,"value":0} | refuted (failed) | proven (success) | **admits** |
| `SOL01-D02` | `allowance_one_below` | `SOL01-D02 -> reverted, value 0` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `SOL01-D02` | `source_balance_one_below` | `SOL01-D02 -> reverted, value 0` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `SOL01-D02` | `recipient_has_no_room` | `SOL01-D02 -> reverted, value 0` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `SOL01-D03` | `floor_rounding` | `SOL01-D03 -> value 2333333333333333333` | 2333333333333333333 | refuted (failed) | proven (success) | **admits** |
| `SOL01-D03` | `exact_division` | `SOL01-D03 -> value 2000000000000000000` | 2000000000000000000 | refuted (failed) | proven (success) | **admits** |
| `SOL01-D03` | `intermediate_exceeds_i64` | `SOL01-D03 -> value 1000000000000000000` | 1000000000000000000 | refuted (failed) | proven (success) | **admits** |
| `SOL01-D05` | `owner_zero_recipient` | `SOL01-D05 -> reverted, failure value 123` | 123 | refuted (failed) | proven (success) | **admits** |
| `SOL01-D05` | `owner_nonzero_recipient` | `SOL01-D05 -> accepted, value 51966` | 51966 | refuted (failed) | proven (success) | **admits** |
| `SOL01-D05` | `nonowner_nonzero_recipient` | `SOL01-D05 -> reverted, failure value 123` | 123 | refuted (failed) | proven (success) | **admits** |
| `SOL01-D06` | `owner_at_max_fee` | `SOL01-D06 -> accepted, value 1000` | 1000 | refuted (failed) | proven (success) | **admits** |
| `SOL01-D06` | `owner_sender_nonowner_origin` | `SOL01-D06 -> accepted, value 1000` | 1000 | refuted (failed) | proven (success) | **admits** |
| `SOL01-D06` | `owner_above_max_fee` | `SOL01-D06 -> reverted, failure value 250` | 250 | proven (success) | not needed | **unconstrained** |
| `SOL01-D06` | `owner_origin_nonowner_sender` | `SOL01-D06 -> reverted, failure value 250` | 250 | refuted (failed) | proven (success) | **admits** |
| `SOL01-D06` | `port_max_fee_exceeds_native` | `SOL01-D06 -> reverted, failure value 250` | 250 | proven (success) | not needed | **unconstrained** |
| `SOL01-D07` | `fee_paid` | `SOL01-D07 -> accepted, owed 0` | {"ok":true,"owed":0} | refuted (failed) | proven (success) | **admits** |
| `SOL01-D07` | `fee_rejected` | `SOL01-D07 -> reverted, owed 7` | {"ok":false,"owed":7} | refuted (failed) | proven (success) | **admits** |
| `SOL01-D07` | `zero_fee` | `SOL01-D07 -> accepted, owed 0` | {"ok":true,"owed":0} | refuted (failed) | proven (success) | **admits** |
| `SOL01-D08` | `position_at_model_cap` | `SOL01-D08 -> accepted, value 10` | {"ok":true,"value":10} | refuted (failed) | proven (success) | **admits** |
| `SOL01-D08` | `paused_vault` | `SOL01-D08 -> reverted, value 0` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `SOL01-D08` | `zero_shares` | `SOL01-D08 -> reverted, value 0` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `SOL02-D06` | `nonhighest_positive_active` | `SOL02-D06 -> accepted, result true` | true | refuted (failed) | proven (success) | **admits** |
| `SOL02-D06` | `nonhighest_zero_active` | `SOL02-D06 -> reverted, failure value false` | false | refuted (failed) | proven (success) | **admits** |
| `SOL02-D06` | `highest_positive_active` | `SOL02-D06 -> reverted, failure value false` | false | refuted (failed) | proven (success) | **admits** |
| `SOL02-D06` | `nonhighest_positive_ended` | `SOL02-D06 -> reverted, failure value false` | false | proven (success) | not needed | **unconstrained** |
| `SOL02-D07` | `deployer_valid_first_init` | `SOL02-D07 -> accepted, result true` | true | refuted (failed) | proven (success) | **admits** |
| `SOL02-D07` | `deployer_second_init` | `SOL02-D07 -> reverted, failure value false` | false | refuted (failed) | proven (success) | **admits** |
| `SOL02-D07` | `invalid_seller` | `SOL02-D07 -> reverted, failure value false` | false | proven (success) | not needed | **unconstrained** |
| `SOL02-D07` | `invalid_duration` | `SOL02-D07 -> reverted, failure value false` | false | proven (success) | not needed | **unconstrained** |
| `SOL02-D07` | `invalid_increment` | `SOL02-D07 -> reverted, failure value false` | false | proven (success) | not needed | **unconstrained** |
| `SOL02-D07` | `nondeployer` | `SOL02-D07 -> reverted, failure value false` | false | refuted (failed) | proven (success) | **admits** |
| `SOL02-D08` | `duration_equals_maximum` | `SOL02-D08 -> accepted, value 1731536000` | {"ok":true,"value":1731536000} | refuted (failed) | proven (success) | **admits** |
| `SOL02-D08` | `wrong_caller` | `SOL02-D08 -> reverted, value 0` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `SOL02-D08` | `invalid_increment` | `SOL02-D08 -> reverted, value 0` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `SOL02-D08` | `invalid_max_duration` | `SOL02-D08 -> reverted, value 0` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `SOL02-D08` | `duration_exceeds_maximum` | `SOL02-D08 -> reverted, value 0` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `SOL02-D08` | `zero_duration` | `SOL02-D08 -> reverted, value 0` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `SOL02-D11` | `outbid` | `bid -> bid_of 0, pending 1` | {"bid_of":0,"pending":1} | refuted (failed) | proven (success) | **admits** |
| `SOL02-D11` | `rebid` | `bid -> bid_of 2, pending 1` | {"bid_of":2,"pending":1} | refuted (failed) | proven (success) | **admits** |
| `SOL02-D11` | `first` | `bid -> bid_of 0, pending 0` | {"bid_of":0,"pending":0} | proven (success) | not needed | **unconstrained** |
| `SOL03-D01` | `floor_rounding` | `SOL03-D01 -> value 333333333333333333` | 333333333333333333 | refuted (failed) | proven (success) | **admits** |
| `SOL03-D01` | `exact_division` | `SOL03-D01 -> value 1000000000000000005` | 1000000000000000005 | refuted (failed) | proven (success) | **admits** |
| `SOL03-D01` | `intermediate_exceeds_i64` | `SOL03-D01 -> value 20000000` | 20000000 | refuted (failed) | proven (success) | **admits** |
| `SOL03-D01` | `zero_rate_false_value_side` | `SOL03-D01 -> value 9` | 9 | refuted (failed) | proven (success) | **admits** |
| `SOL03-D02` | `rpt_equals_paid` | `earned -> accepted, value 3` | {"ok":true,"value":3} | refuted (failed) | proven (success) | **admits** |
| `SOL03-D02` | `rpt_one_above_paid` | `earned -> accepted, value 3` | {"ok":true,"value":3} | refuted (failed) | proven (success) | **admits** |
| `SOL03-D02` | `nondividing` | `earned -> accepted, value 5` | {"ok":true,"value":5} | refuted (failed) | proven (success) | **admits** |
| `SOL03-D02` | `exact_division` | `earned -> accepted, value 5` | {"ok":true,"value":5} | refuted (failed) | proven (success) | **admits** |
| `SOL03-D02` | `large_intermediate` | `earned -> accepted, value 23` | {"ok":true,"value":23} | refuted (failed) | proven (success) | **admits** |
| `SOL03-D02` | `rpt_one_below_paid` | `earned -> reverted, value 0` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `SOL03-D03` | `owner_zero_duration` | `SOL03-D03 -> reverted, failure value false` | false | refuted (failed) | proven (success) | **admits** |
| `SOL03-D03` | `owner_funded_duration_one` | `SOL03-D03 -> accepted, result true` | true | refuted (failed) | proven (success) | **admits** |
| `SOL03-D03` | `owner_underfunded` | `SOL03-D03 -> reverted, failure value false` | false | proven (success) | not needed | **unconstrained** |
| `SOL03-D03` | `owner_zero_rate` | `SOL03-D03 -> reverted, failure value false` | false | proven (success) | not needed | **unconstrained** |
| `SOL03-D03` | `owner_active_period` | `SOL03-D03 -> accepted, result true` | true | refuted (failed) | proven (success) | **admits** |
| `SOL03-D03` | `nonowner_funded` | `SOL03-D03 -> reverted, failure value false` | false | refuted (failed) | proven (success) | **admits** |
| `SOL03-D08` | `transfer_succeeds` | `SOL03-D08 -> accepted, owed 0` | {"ok":true,"owed":0} | refuted (failed) | proven (success) | **admits** |
| `SOL03-D08` | `transfer_reverts` | `SOL03-D08 -> reverted, owed 7` | {"ok":false,"owed":7} | refuted (failed) | proven (success) | **admits** |
| `SOL03-D08` | `zero_amount` | `SOL03-D08 -> reverted, owed 0` | {"ok":false,"owed":0} | refuted (failed) | proven (success) | **admits** |
| `TS01-D07` | `missing` | `parsePriority(undefined) -> 3` | {"ok":true,"value":3} | refuted (failed) | proven (success) | **admits** |
| `TS01-D07` | `low` | `parsePriority(0) -> priority must be between 1 and 5` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `TS01-D07` | `one` | `parsePriority(1) -> 1` | {"ok":true,"value":1} | refuted (failed) | proven (success) | **admits** |
| `TS01-D07` | `mid` | `parsePriority(3) -> 3` | {"ok":true,"value":3} | refuted (failed) | proven (success) | **admits** |
| `TS01-D07` | `five` | `parsePriority(5) -> 5` | {"ok":true,"value":5} | refuted (failed) | proven (success) | **admits** |
| `TS01-D07` | `high` | `parsePriority(6) -> priority must be between 1 and 5` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `TS01-D07` | `nan` | `parsePriority("not-a-number") -> priority must be between 1 and 5` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `TS01-D12` | `full_page` | `paginate(n=8, page=2, size=4) -> 4` | 4 | refuted (failed) | proven (success) | **admits** |
| `TS01-D12` | `partial_final_page` | `paginate(n=10, page=3, size=4) -> 2` | 2 | refuted (failed) | proven (success) | **admits** |
| `TS01-D12` | `first_page_past_end` | `paginate(n=10, page=4, size=4) -> 0` | 0 | refuted (failed) | proven (success) | **admits** |
| `TS01-D12` | `empty_list` | `paginate(n=0, page=1, size=4) -> 0` | 0 | refuted (failed) | proven (success) | **admits** |
| `TS02-D05` | `one_second_before_day` | `clicksPerDay(5, 0, 86399) -> 5` | 5 | refuted (failed) | proven (success) | **admits** |
| `TS02-D05` | `exactly_one_day` | `clicksPerDay(5, 0, 86400) -> 5` | 5 | refuted (failed) | proven (success) | **admits** |
| `TS03-D03` | `nonintegral_quotient` | `effectiveTaxRate(1, 3) -> 33.33333333333333` | null | proven (success) | not needed | **unconstrained** |
| `TS03-D03` | `exact_division` | `effectiveTaxRate(1, 1) -> 100` | 100 | refuted (failed) | proven (success) | **admits** |
| `TS03-D03` | `safe_integer_edge` | `effectiveTaxRate(90071992547409, 100) -> 90071992547409` | 90071992547409 | refuted (failed) | proven (success) | **admits** |
| `TS03-D03` | `over_safe_integer_edge` | `effectiveTaxRate(90071992547410, 100) -> 90071992547410` | 90071992547410 | proven (success) | not needed | **unconstrained** |
| `TS03-D03` | `zero_tax` | `effectiveTaxRate(0, 7) -> 0` | 0 | refuted (failed) | proven (success) | **admits** |
| `TS03-D03` | `zero_net` | `effectiveTaxRate(1, 0) -> 0` | 0 | refuted (failed) | proven (success) | **admits** |
| `TS03-D04` | `negative` | `parseItem(quantity=-1) -> SKU-1: quantity must be a positive integer` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `TS03-D04` | `zero` | `parseItem(quantity=0) -> SKU-1: quantity must be a positive integer` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `TS03-D04` | `one` | `parseItem(quantity=1) -> 1` | {"ok":true,"value":1} | refuted (failed) | proven (success) | **admits** |
| `TS03-D04` | `two` | `parseItem(quantity=2) -> 2` | {"ok":true,"value":2} | refuted (failed) | proven (success) | **admits** |
| `TS03-D09` | `minus_one` | `applyDiscount(1000, -1) -> discount must be between 0 and 100` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `TS03-D09` | `zero` | `applyDiscount(1000, 0) -> 1000` | {"ok":true,"value":1000} | refuted (failed) | proven (success) | **admits** |
| `TS03-D09` | `exact_division` | `applyDiscount(1000, 50) -> 500` | {"ok":true,"value":500} | refuted (failed) | proven (success) | **admits** |
| `TS03-D09` | `safe_integer_edge` | `applyDiscount(90071992547409, 100) -> 0` | {"ok":true,"value":0} | refuted (failed) | proven (success) | **admits** |
| `TS03-D09` | `over_safe_integer_edge` | `applyDiscount(90071992547410, 100) -> 0` | {"ok":true,"value":0} | refuted (failed) | proven (success) | **admits** |
| `TS03-D09` | `one` | `applyDiscount(1000, 1) -> 990` | {"ok":true,"value":990} | refuted (failed) | proven (success) | **admits** |
| `TS03-D09` | `half` | `applyDiscount(1000, 50) -> 500` | {"ok":true,"value":500} | refuted (failed) | proven (success) | **admits** |
| `TS03-D09` | `full` | `applyDiscount(1000, 100) -> 0` | {"ok":true,"value":0} | refuted (failed) | proven (success) | **admits** |
| `TS03-D09` | `over_hundred` | `applyDiscount(1000, 101) -> discount must be between 0 and 100` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |

Verifier: `mumei 0.7.1`.
Boundary inputs: 221.
