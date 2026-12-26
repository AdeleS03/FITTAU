-- Report 4: use of the free special-workout entitlement
USE fittau;

SELECT T.UserID, T.FullName,
       YEAR(R.WorkoutDate) AS WorkoutYear,
       MONTH(R.WorkoutDate) AS WorkoutMonth,
       SUM(CASE WHEN R.CancelledAt IS NULL THEN 1 ELSE 0 END) AS ActiveSpecialRegs,
       SUM(CASE WHEN R.CancelledAt IS NULL AND R.PaidAmount = 0 THEN 1 ELSE 0 END) AS FreeRegs,
       SUM(CASE WHEN R.PaidAmount > 0 THEN 1 ELSE 0 END) AS PaidRegs,
       SUM(R.PaidAmount) AS TotalPaid
FROM Trainees AS T JOIN Registrations AS R
     ON T.UserID = R.TraineeID
     JOIN FixedSlots AS F
     ON R.SlotID = F.SlotID
WHERE F.SlotKind = 'SPECIAL'
GROUP BY T.UserID, T.FullName, YEAR(R.WorkoutDate), MONTH(R.WorkoutDate)
ORDER BY T.UserID, WorkoutYear, WorkoutMonth;
