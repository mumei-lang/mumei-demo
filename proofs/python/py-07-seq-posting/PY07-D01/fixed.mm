struct PostingResult {
    accepted: bool,
    seq: i64,
    balance: i64,
}

atom apply_posting(last_seq: i64, posting_seq: i64, balance: i64, amount: i64) -> PostingResult
    requires: last_seq >= 0 && posting_seq >= 0 && balance >= 0 && amount >= 0 &&
        balance + amount <= 1000000000 && last_seq <= 1000000000 && posting_seq <= 1000000000;
    ensures: ((posting_seq > last_seq) => (result.accepted && result.seq == posting_seq && result.balance == balance + amount));
    body: {
        if posting_seq <= last_seq { PostingResult { accepted: false, seq: last_seq, balance: balance } } else { PostingResult { accepted: true, seq: posting_seq, balance: balance + amount } }
    }
