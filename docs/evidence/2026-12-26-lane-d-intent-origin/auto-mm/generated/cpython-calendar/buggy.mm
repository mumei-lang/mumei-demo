atom weekday_name_table(width: i64, mon: i64, tue: i64, wed: i64, thu: i64, fri: i64, sat: i64, sun: i64) -> i64
    requires: true;
    ensures: true;
    body: {
        if width == 0 {
            mon
        } else {
            if width == 1 {
                tue
            } else {
                if width == 2 {
                    wed
                } else {
                    if width == 3 {
                        thu
                    } else {
                        if width == 4 {
                            fri
                        } else {
                            if width == 5 {
                                sat
                            } else {
                                sun
                            }
                        }
                    }
                }
            }
        }
    };