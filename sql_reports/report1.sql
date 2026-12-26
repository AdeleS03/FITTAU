-- Report 1: occupancy by fixed slot
USE fittau;

SELECT F.Weekday, F.StartTime, F.SlotKind,
       COUNT(*) AS WorkoutsHeld,
       AVG(P.NumParticipants) AS AvgParticipants
FROM FixedSlots AS F JOIN
     (SELECT W.SlotID, W.WorkoutDate, COUNT(R.TraineeID) AS NumParticipants
      FROM Workouts AS W LEFT JOIN Registrations AS R
           ON W.SlotID = R.SlotID
           AND W.WorkoutDate = R.WorkoutDate
           AND R.CancelledAt IS NULL
      WHERE W.WorkoutDate < CURDATE()
      GROUP BY W.SlotID, W.WorkoutDate) AS P
     ON F.SlotID = P.SlotID
GROUP BY F.SlotID, F.Weekday, F.StartTime, F.SlotKind
ORDER BY AvgParticipants DESC;
