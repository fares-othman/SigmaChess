SET @ddl = IF(EXISTS(SELECT 1 FROM information_schema.columns
  WHERE table_schema=DATABASE() AND table_name='users' AND column_name='avatar'),
  'SELECT 1', 'ALTER TABLE users ADD COLUMN avatar MEDIUMBLOB NULL');
PREPARE migration FROM @ddl;
EXECUTE migration;
DEALLOCATE PREPARE migration;
