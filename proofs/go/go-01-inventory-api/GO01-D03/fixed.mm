struct Stock {
    ok: bool,
    stock: i64,
    reserved: i64,
}

atom releaseHandler(stock: i64, reserved: i64, qty: i64, request_valid: bool, item_exists: bool) -> Stock
    requires: stock >= 0 && reserved >= 0;
    ensures: (((result.ok => result.reserved >= 0) && ((request_valid && item_exists && stock <= 2147483647 && reserved <= 2147483647 && qty <= 2147483647 && qty > 0 && reserved >= qty) => result.ok)) && ((result.ok && stock + qty <= 2147483647) => (result.stock == stock + qty && result.reserved == reserved - qty))) && ((request_valid && item_exists && qty == 0) => result.ok == false);
    body: {
        if qty <= 0 { Stock { ok: false, stock: stock, reserved: reserved } }
        else { if reserved < qty { Stock { ok: false, stock: stock, reserved: reserved } }
        else { Stock { ok: true, stock: stock + qty, reserved: reserved - qty } } }
    }
