-- Report 5: daily summary
USE fittau;

SELECT P.WorkoutDate,
       COUNT(*) AS WorkoutsHeld,
       SUM(P.ActiveRegs) AS ActiveRegs,
       SUM(P.CancelledRegs) AS CancelledRegs,
       SUM(P.PaidTotal) AS TotalPaid
FROM (SELECT W.SlotID, W.WorkoutDate,
             SUM(CASE WHEN R.TraineeID IS NOT NULL AND R.CancelledAt IS NULL
                      THEN 1 ELSE 0 END) AS ActiveRegs,
             SUM(CASE WHEN R.CancelledAt IS NOT NULL THEN 1 ELSE 0 END) AS CancelledRegs,
             SUM(CASE WHEN R.PaidAmount IS NULL THEN 0 ELSE R.PaidAmount END) AS PaidTotal
      FROM Workouts AS W LEFT JOIN Registrations AS R
           ON W.SlotID = R.SlotID
           AND W.WorkoutDate = R.WorkoutDate
      WHERE W.WorkoutDate < CURDATE()
      GROUP BY W.SlotID, W.WorkoutDate) AS P
GROUP BY P.WorkoutDate
ORDER BY P.WorkoutDate;
