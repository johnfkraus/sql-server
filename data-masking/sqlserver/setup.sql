USE [unclas];
-- USE [secret];
GO

CREATE TABLE dbo.FieldOffices (
    OfficeID   VARCHAR(20)  NOT NULL PRIMARY KEY,
    OfficeName VARCHAR(100) NOT NULL
);

CREATE TABLE dbo.Corporations (
    CorpID   VARCHAR(20)  NOT NULL PRIMARY KEY,
    CorpName VARCHAR(100) NOT NULL
);


-- detect changes
USE unclas
GO 

SELECT
    f.CorpID,
    c.CorpName,
    f.OfficeID     AS OldOfficeID,
    s.OfficeID     AS NewOfficeID,
    s.EffectiveDate
FROM dbo.Friends f
INNER JOIN dbo.Friends_Staging s ON f.CorpID = s.CorpID
INNER JOIN dbo.Corporations c    ON f.CorpID = c.CorpID
WHERE f.OfficeID <> s.OfficeID;