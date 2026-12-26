-- FITTAU: creates the database and its 10 tables (empty).
-- Run the whole file once, in this order: parent tables come before the tables that point to them.

CREATE DATABASE IF NOT EXISTS fittau CHARACTER SET utf8mb4;
USE fittau;

-- Users: ISA with total coverage and no overlap, so one table per subgroup

CREATE TABLE Managers (
    UserID       CHAR(9)      NOT NULL,
    FullName     VARCHAR(100) NOT NULL,
    Phone        VARCHAR(20)  NOT NULL,
    BirthDate    DATE         NOT NULL,
    Email        VARCHAR(254) NOT NULL UNIQUE,
    PasswordHash VARCHAR(255) NOT NULL,
    PRIMARY KEY (UserID)
);

CREATE TABLE Trainees (
    UserID       CHAR(9)      NOT NULL,
    FullName     VARCHAR(100) NOT NULL,
    Phone        VARCHAR(20)  NOT NULL,
    BirthDate    DATE         NOT NULL,
    Email        VARCHAR(254) NOT NULL UNIQUE,
    PasswordHash VARCHAR(255) NOT NULL,
    City         VARCHAR(80)  NOT NULL,
    Street       VARCHAR(120) NOT NULL,
    HouseNumber  VARCHAR(15)  NOT NULL,
    RegisteredOn DATE         NOT NULL,
    HealthSigned BOOLEAN      NOT NULL DEFAULT FALSE,
    IsApproved   BOOLEAN      NOT NULL DEFAULT FALSE,
    PRIMARY KEY (UserID)
);

-- Memberships

CREATE TABLE MembershipPlans (
    PlanName       VARCHAR(10)      NOT NULL,   -- MONTHLY / ANNUAL
    DurationMonths TINYINT UNSIGNED NOT NULL,   -- 1 / 12
    CurrentPrice   DECIMAL(10,2)    NOT NULL,
    PRIMARY KEY (PlanName)
);

CREATE TABLE MembershipPurchases (
    PurchaseID  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    TraineeID   CHAR(9)         NOT NULL,
    PlanName    VARCHAR(10)     NOT NULL,
    PurchasedAt DATETIME        NOT NULL,
    StartDate   DATE            NOT NULL,
    PaidAmount  DECIMAL(10,2)   NOT NULL,
    PRIMARY KEY (PurchaseID),
    FOREIGN KEY (TraineeID) REFERENCES Trainees (UserID)          ON DELETE RESTRICT,
    FOREIGN KEY (PlanName)  REFERENCES MembershipPlans (PlanName) ON DELETE RESTRICT
);

-- Coaches and special workout types

CREATE TABLE Coaches (
    CoachID   CHAR(9)      NOT NULL,
    FullName  VARCHAR(100) NOT NULL,
    Phone     VARCHAR(20)  NOT NULL,
    BirthDate DATE         NOT NULL,
    RemovedAt DATETIME     NULL,                -- NULL = active coach
    PRIMARY KEY (CoachID)
);

CREATE TABLE SpecialWorkoutTypes (
    TypeID       INT UNSIGNED     NOT NULL AUTO_INCREMENT,
    Name         VARCHAR(100)     NOT NULL,
    Difficulty   TINYINT UNSIGNED NOT NULL,     -- 1-5
    Capacity     TINYINT UNSIGNED NOT NULL,     -- 1-20
    CurrentPrice DECIMAL(10,2)    NOT NULL,     -- greater than 0
    PRIMARY KEY (TypeID)
);

CREATE TABLE CoachCertifications (
    CoachID CHAR(9)      NOT NULL,
    TypeID  INT UNSIGNED NOT NULL,
    PRIMARY KEY (CoachID, TypeID),
    FOREIGN KEY (CoachID) REFERENCES Coaches (CoachID)            ON DELETE RESTRICT,
    FOREIGN KEY (TypeID)  REFERENCES SpecialWorkoutTypes (TypeID) ON DELETE RESTRICT
);

-- Weekly slots, workouts and registrations

CREATE TABLE FixedSlots (
    SlotID    INT UNSIGNED              NOT NULL AUTO_INCREMENT,
    SlotKind  ENUM('REGULAR','SPECIAL') NOT NULL,
    Weekday   TINYINT UNSIGNED          NOT NULL,   -- 1 = Sunday ... 7 = Saturday
    StartTime TIME                      NOT NULL,
    PRIMARY KEY (SlotID),
    UNIQUE (SlotKind, Weekday, StartTime)
);

CREATE TABLE Workouts (
    SlotID      INT UNSIGNED NOT NULL,
    WorkoutDate DATE         NOT NULL,
    CoachID     CHAR(9)      NOT NULL,
    ManagerID   CHAR(9)      NOT NULL,
    TypeID      INT UNSIGNED NULL,                  -- NULL = regular workout
    PRIMARY KEY (SlotID, WorkoutDate),
    FOREIGN KEY (SlotID)    REFERENCES FixedSlots (SlotID)          ON DELETE RESTRICT,
    FOREIGN KEY (CoachID)   REFERENCES Coaches (CoachID)            ON DELETE RESTRICT,
    FOREIGN KEY (ManagerID) REFERENCES Managers (UserID)            ON DELETE RESTRICT,
    FOREIGN KEY (TypeID)    REFERENCES SpecialWorkoutTypes (TypeID) ON DELETE RESTRICT
);

CREATE TABLE Registrations (
    TraineeID    CHAR(9)       NOT NULL,
    SlotID       INT UNSIGNED  NOT NULL,
    WorkoutDate  DATE          NOT NULL,
    RegisteredAt DATETIME      NOT NULL,
    CancelledAt  DATETIME      NULL,                -- NULL = active registration
    PaidAmount   DECIMAL(10,2) NOT NULL DEFAULT 0,
    PRIMARY KEY (TraineeID, SlotID, WorkoutDate),
    FOREIGN KEY (TraineeID)           REFERENCES Trainees (UserID)              ON DELETE RESTRICT,
    FOREIGN KEY (SlotID, WorkoutDate) REFERENCES Workouts (SlotID, WorkoutDate) ON DELETE RESTRICT
);

-- Check: should list 10 tables
SHOW TABLES;
