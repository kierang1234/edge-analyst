from quantscreen.bt.scanner import labels


def test_validated_date_comes_from_the_holdout_ledger_not_file_times():
    # Render's fresh checkout resets file modified times; the date must come from the recorded holdout use
    assert labels()["validated_at"] == "2026-11-05"
