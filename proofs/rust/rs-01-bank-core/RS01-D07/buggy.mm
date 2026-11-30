atom close_account(queued: i64, account_exists: bool) -> bool
    requires: queued >= 0;
    ensures: (result => queued == 0) && ((account_exists && queued == 0) => result);
    body: {
        true
    }
