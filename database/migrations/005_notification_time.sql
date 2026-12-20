-- Legacy notices have no timestamp. Preserve that unknown value as NULL.
SET @ddl = IF(EXISTS(SELECT 1 FROM information_schema.columns
  WHERE table_schema=DATABASE() AND table_name='notifications' AND column_name='created_at'),
  'SELECT 1', 'ALTER TABLE notifications ADD COLUMN created_at DATETIME(3) NULL');
PREPARE migration FROM @ddl;
EXECUTE migration;
DEALLOCATE PREPARE migration;
