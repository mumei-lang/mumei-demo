package ledger

// mayDebit authorizes a positive amount no greater than the current balance.
func mayDebit(balance int64, amount int64) bool {
	return amount > 0 && amount <= balance
}
