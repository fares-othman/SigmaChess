-- Run with the target MySQL schema selected. Older invitations expire on upgrade.
SET @ddl = IF(EXISTS(SELECT 1 FROM information_schema.columns
  WHERE table_schema=DATABASE() AND table_name='challenges' AND column_name='rated'),
  'SELECT 1', 'ALTER TABLE challenges ADD COLUMN rated BOOLEAN NOT NULL DEFAULT FALSE');
PREPARE migration FROM @ddl;
EXECUTE migration;
DEALLOCATE PREPARE migration;
SET @ddl = IF(EXISTS(SELECT 1 FROM information_schema.columns
  WHERE table_schema=DATABASE() AND table_name='challenges' AND column_name='expires_at'),
  'SELECT 1', 'ALTER TABLE challenges ADD COLUMN expires_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)');
PREPARE migration FROM @ddl;
EXECUTE migration;
DEALLOCATE PREPARE migration;
