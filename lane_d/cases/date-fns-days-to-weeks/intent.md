# Intended behaviour of `daysToWeeks` (date-fns)

The upstream documentation below is quoted verbatim.

```ts
/**
 * @name daysToWeeks
 * @category Conversion Helpers
 * @summary Convert days to weeks.
 *
 * @description
 * Convert a number of days to a full number of weeks.
 *
 * @typeParam DateType - The `Date` type, the function operates on. Gets inferred from passed arguments. Allows to use extensions like [`UTCDate`](https://github.com/date-fns/utc).
 *
 * @param days - The number of days to be converted
 *
 * @returns The number of days converted in weeks
 *
 * @example
 * // Convert 14 days to weeks:
 * const result = daysToWeeks(14)
 * //=> 2
 *
 * @example
 * // It uses floor rounding:
 * const result = daysToWeeks(13)
 * //=> 1
 */
export function daysToWeeks(days: number): number
```

## Function to specify

Specify the function `days_to_weeks(days: i64) -> i64`.

- `days`: an integral number of days; it may be negative.
- `result`: the number of weeks that `daysToWeeks(days)` returns.
