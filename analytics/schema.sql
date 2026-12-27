CREATE TABLE IF NOT EXISTS totals (
  day TEXT NOT NULL,
  release TEXT NOT NULL CHECK (release IN ('7.3', 'test')),
  bucket INTEGER NOT NULL CHECK (bucket BETWEEN 0 AND 14),
  n INTEGER NOT NULL CHECK (n > 0),
  PRIMARY KEY (day, release, bucket)
) WITHOUT ROWID;
