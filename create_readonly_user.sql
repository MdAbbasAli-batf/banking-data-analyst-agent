-- Creates the read-only login that the agent's tools connect with.
-- Run by setup_db.sh. Safe to run more than once.
-- READER_USER and READER_PASSWORD are sqlcmd variables passed with -v.

USE master;
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = N'$(READER_USER)')
    CREATE LOGIN [$(READER_USER)] WITH PASSWORD = N'$(READER_PASSWORD)';
ELSE
    ALTER LOGIN [$(READER_USER)] WITH PASSWORD = N'$(READER_PASSWORD)';
GO

USE BankDemo;
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'$(READER_USER)')
    CREATE USER [$(READER_USER)] FOR LOGIN [$(READER_USER)];
ALTER ROLE db_datareader ADD MEMBER [$(READER_USER)];
GO
