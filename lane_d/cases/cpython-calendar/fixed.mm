atom weekday_name_table(width: i64, mon: i64, tue: i64, wed: i64, thu: i64, fri: i64, sat: i64, sun: i64) -> i64
  requires: mon >= 0 && tue >= 0 && wed >= 0 && thu >= 0 && fri >= 0 && sat >= 0 && sun >= 0;
  ensures: (result == 1 && width >= mon && width >= tue && width >= wed && width >= thu && width >= fri && width >= sat && width >= sun) ||
           (result == 0 && (width < mon || width < tue || width < wed || width < thu || width < fri || width < sat || width < sun));
  effects: [];
  body: {
    let a = if mon >= tue { mon } else { tue };
    let b = if a >= wed { a } else { wed };
    let c = if b >= thu { b } else { thu };
    let d = if c >= fri { c } else { fri };
    let e = if d >= sat { d } else { sat };
    let longest = if e >= sun { e } else { sun };
    if width >= longest { 1 } else { 0 }
  };
