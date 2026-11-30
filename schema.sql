PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS ledger (
  ts TEXT, kind TEXT, key TEXT, bytes INTEGER, usd REAL, note TEXT);
CREATE TABLE IF NOT EXISTS doc (
  id TEXT PRIMARY KEY, title TEXT, agency TEXT, type TEXT,
  date_event TEXT, date_released TEXT, source_url TEXT, mirror_url TEXT,
  sha256_expected TEXT, sha256_actual TEXT, path TEXT, size_bytes INTEGER,
  status TEXT, retrieved TEXT);
CREATE TABLE IF NOT EXISTS extraction (
  doc_id TEXT PRIMARY KEY, chars INTEGER, method TEXT, path TEXT, ok INTEGER);
CREATE TABLE IF NOT EXISTS defect (
  id INTEGER PRIMARY KEY AUTOINCREMENT, doc_id TEXT, class TEXT,
  detail TEXT, severity TEXT);
CREATE TABLE IF NOT EXISTS event (
  id TEXT PRIMARY KEY, label TEXT, date_utc TEXT, lat REAL, lon REAL,
  azimuth REAL, elevation REAL, channel_mask INTEGER, status TEXT);
CREATE INDEX IF NOT EXISTS ix_doc_status ON doc(status);
