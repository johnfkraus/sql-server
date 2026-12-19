USE unclas
GO

CREATE TABLE field_offices (
    office_id VARCHAR(20) PRIMARY KEY,
    office_name VARCHAR(100) NOT NULL
);

CREATE TABLE corporations (
    corp_id VARCHAR(20) PRIMARY KEY,
    corp_name VARCHAR(100) NOT NULL
);

CREATE TABLE friends (
    corp_id VARCHAR(20) NOT NULL,
    office_id VARCHAR(20) NOT NULL,
    effective_date DATE NOT NULL,
    PRIMARY KEY (corp_id, effective_date),
    FOREIGN KEY (corp_id) REFERENCES corporations(corp_id),
    FOREIGN KEY (office_id) REFERENCES field_offices(office_id)
);

-- Verify which corporations changed their assigned Field Office
SELECT 
    old_f.corp_id,
    old_f.office_id AS previous_office_id,
    new_f.office_id AS new_office_id,
    new_f.effective_date
FROM friends old_f
JOIN friends_new new_f ON old_f.corp_id = new_f.corp_id
WHERE old_f.office_id <> new_f.office_id;
