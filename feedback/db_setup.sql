-- ============================================================
-- PhysioLens Feedback Form  –  Database Setup
-- Run this script once in SSMS against your target database.
-- ============================================================

-- 1. Create the database (skip if it already exists)
IF NOT EXISTS (SELECT name FROM sys.databases WHERE name = N'PhysioLensDB')
BEGIN
    CREATE DATABASE PhysioLensDB;
END
GO

USE PhysioLensDB;
GO

-- 2. Feedback table
IF NOT EXISTS (
    SELECT 1 FROM INFORMATION_SCHEMA.TABLES
    WHERE TABLE_NAME = 'Feedback'
)
BEGIN
    CREATE TABLE Feedback (
        FeedbackID   INT IDENTITY(1,1) PRIMARY KEY,
        FullName     NVARCHAR(100)    NOT NULL,
        Email        NVARCHAR(150)        NULL,
        Rating       TINYINT          NOT NULL CHECK (Rating BETWEEN 1 AND 5),
        Category     NVARCHAR(50)     NOT NULL,   -- e.g. UI, Accuracy, Performance, General
        Comments     NVARCHAR(1000)       NULL,
        WouldRecommend BIT            NOT NULL DEFAULT 1,
        SubmittedAt  DATETIME2        NOT NULL DEFAULT SYSUTCDATETIME()
    );
END
GO

-- 3. Stored procedure – insert feedback
CREATE OR ALTER PROCEDURE usp_InsertFeedback
    @FullName        NVARCHAR(100),
    @Email           NVARCHAR(150),
    @Rating          TINYINT,
    @Category        NVARCHAR(50),
    @Comments        NVARCHAR(1000),
    @WouldRecommend  BIT
AS
BEGIN
    SET NOCOUNT ON;

    INSERT INTO Feedback (FullName, Email, Rating, Category, Comments, WouldRecommend)
    VALUES (@FullName, @Email, @Rating, @Category, @Comments, @WouldRecommend);

    SELECT SCOPE_IDENTITY() AS NewFeedbackID;
END
GO

-- 4. Stored procedure – retrieve all feedback (for admin view)
CREATE OR ALTER PROCEDURE usp_GetAllFeedback
AS
BEGIN
    SET NOCOUNT ON;

    SELECT
        FeedbackID,
        FullName,
        Email,
        Rating,
        Category,
        Comments,
        WouldRecommend,
        FORMAT(SubmittedAt, 'yyyy-MM-dd HH:mm') AS SubmittedAt
    FROM Feedback
    ORDER BY SubmittedAt DESC;
END
GO

PRINT 'PhysioLens feedback schema created successfully.';
