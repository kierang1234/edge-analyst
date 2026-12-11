from quantscreen.journal.copy_pg import create_sql


def test_create_sql_keeps_serial_and_primary_key():
    cols = [("id", "integer", "nextval('plans_id_seq'::regclass)", "NO"), ("market", "text", None, "YES"),
            ("r", "double precision", None, "YES"), ("img", "bytea", None, "NO"), ("n", "bigint", "0", "YES")]
    sql = create_sql("plans", cols, ["id"])
    assert '"id" SERIAL' in sql and '"market" TEXT' in sql and '"r" DOUBLE PRECISION' in sql
    assert '"img" BYTEA NOT NULL' in sql and '"n" BIGINT DEFAULT 0' in sql and 'PRIMARY KEY ("id")' in sql
