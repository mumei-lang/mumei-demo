from calendar import day_abbr, day_name


class TextCalendar:
    def formatweekday(self, day, width):
        """
        Returns a formatted week day name.
        """
        if width >= max(map(len, day_name)):
            names = day_name
        else:
            names = day_abbr
        return names[day][:width].center(width)
