-- Report 3: coach activity
USE fittau;

SELECT C.CoachID, C.FullName,
       SUM(CASE WHEN P.TypeID IS NULL THEN 1 ELSE 0 END) AS RegularWorkouts,
       SUM(CASE WHEN P.TypeID IS NULL THEN P.NumParticipants ELSE 0 END) AS RegularRegs,
       SUM(CASE WHEN P.TypeID IS NOT NULL THEN 1 ELSE 0 END) AS SpecialWorkouts,
       SUM(CASE WHEN P.TypeID IS NOT NULL THEN P.NumParticipants ELSE 0 END) AS SpecialRegs,
       COUNT(*) AS TotalWorkouts
FROM Coaches AS C JOIN
     (SELECT W.SlotID, W.WorkoutDate, W.CoachID, W.TypeID,
             COUNT(R.TraineeID) AS NumParticipants
      FROM Workouts AS W LEFT JOIN Registrations AS R
           ON W.SlotID = R.SlotID
           AND W.WorkoutDate = R.WorkoutDate
           AND R.CancelledAt IS NULL
      WHERE W.WorkoutDate < CURDATE()
      GROUP BY W.SlotID, W.WorkoutDate, W.CoachID, W.TypeID) AS P
     ON C.CoachID = P.CoachID
GROUP BY C.CoachID, C.FullName
ORDER BY TotalWorkouts DESC;
