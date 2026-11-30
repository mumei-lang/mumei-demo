atom effectiveTaxRate(tax: i64, net: i64) -> i64
    requires: tax >= 0 && net >= 0;
    ensures: (net == 0 => result == 0) && ((net > 0 && (tax * 100) % net == 0 && tax * 100 <= 9007199254740991 && tax * 100 >= (0 - 9007199254740991)) => result == tax * 100 / net);
    body: {
        if net == 0 { 0 } else { tax * 100 / net }
    }
