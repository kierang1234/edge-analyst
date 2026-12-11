from quantscreen.journal.copy_pg import create_sql


def test_create_sql_keeps_serial_and_primary_key():
    cols = [("id", "integer", "nextval('plans_id_seq'::regclass)", "NO"), ("market", "text", None, "YES"),
            ("r", "double precision", None, "YES"), ("img", "bytea", None, "NO"), ("n", "bigint", "0", "YES")]
    sql = create_sql("plans", cols, ["id"])
    assert '"id" SERIAL' in sql and '"market" TEXT' in sql and '"r" DOUBLE PRECISION' in sql
    assert '"img" BYTEA NOT NULL' in sql and '"n" BIGINT DEFAULT 0' in sql and 'PRIMARY KEY ("id")' in sql


def test_keep_rows_skips_cards_already_there():
    from quantscreen.journal.copy_pg import keep_rows
    names = ["id", "card_id", "market"]
    rows = [(1, "fwd:a", "QQQ"), (2, "fwd:b", "SPY"), (3, None, "GLD")]
    assert keep_rows(rows, names, {"fwd:a"}) == [(2, "fwd:b", "SPY"), (3, None, "GLD")]
    assert keep_rows(rows, ["id", "market", "x"], {"fwd:a"}) == rows
