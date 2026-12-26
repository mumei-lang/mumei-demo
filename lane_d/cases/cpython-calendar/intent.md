# Intended behaviour of `TextCalendar.formatweekday` (CPython `calendar`)

The upstream documentation below is quoted verbatim.

```text
    def formatweekday(self, day, width):
        """
        Returns a formatted week day name.
        """

   .. method:: formatweekday(weekday, width)

      Return a string representing the name of a single weekday formatted to
      the specified *width*. The *weekday* parameter is an integer representing
      the day of the week, where ``0`` is Monday and ``6`` is Sunday.
```

## Function to specify

Specify the function
`weekday_name_table(width: i64, mon: i64, tue: i64, wed: i64, thu: i64, fri: i64, sat: i64, sun: i64) -> i64`.
It models only which weekday-name table `formatweekday(day, width)` uses.

- `width`: the requested width.
- `mon` ... `sun`: the lengths of the full weekday names in the current locale.
- `result`: 1 when full weekday names are used, 0 when abbreviated names are used.
