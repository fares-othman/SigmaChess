-- Additive upgrade for checkouts that installed the 23-table foundation.
CREATE TABLE IF NOT EXISTS google_handoffs (
  challenge BINARY(32) PRIMARY KEY,
  proof_hash BINARY(32) NOT NULL,
  google_subject VARCHAR(255) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  email VARCHAR(254) NOT NULL,
  expires_at DATETIME(3) NOT NULL,
  INDEX handoff_expiry(expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
