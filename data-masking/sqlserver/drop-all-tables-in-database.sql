-- USE [unclas];
USE [secret];
GO

-- 1. Drop all foreign key constraints
DECLARE @dropFK NVARCHAR(MAX) = N'';

SELECT @dropFK += N'ALTER TABLE ' 
    + QUOTENAME(SCHEMA_NAME(t.schema_id)) + N'.' + QUOTENAME(t.name) 
    + N' DROP CONSTRAINT ' + QUOTENAME(f.name) + N';' + CHAR(13)
FROM sys.foreign_keys AS f
INNER JOIN sys.tables AS t ON f.parent_object_id = t.object_id;

EXEC sp_executesql @dropFK;
GO

-- 2. Drop all user tables
DECLARE @dropTables NVARCHAR(MAX) = N'';

SELECT @dropTables += N'DROP TABLE ' 
    + QUOTENAME(SCHEMA_NAME(schema_id)) + N'.' + QUOTENAME(name) + N';' + CHAR(13)
FROM sys.tables
WHERE is_ms_shipped = 0;

EXEC sp_executesql @dropTables;
GO
