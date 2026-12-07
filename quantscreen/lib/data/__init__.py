"""Data adapters for the strategy library. Every row carries `public_utc`: the time the item became public, which is the
earliest time a strategy may use it. Each adapter takes an injectable `get(url) -> bytes` so tests run without the network."""
