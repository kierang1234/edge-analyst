"""Strategy library features. Rule for every function here: the value at bar i (or time t) uses only bars that had CLOSED by
then and items whose `public_utc` <= t. Bars: UTC DatetimeIndex of bar OPEN times, columns Open/High/Low/Close/Volume.
Tests (tests/test_lib_features.py) check that truncating the data after i never changes any value at or before i."""
