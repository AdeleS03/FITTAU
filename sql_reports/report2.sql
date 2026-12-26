-- Report 2: trainee preferences by age group
USE fittau;

SELECT A.AgeGroup,
       COUNT(DISTINCT R.TraineeID) AS NumTrainees,
       COUNT(*) AS NumRegistrations,
       SUM(CASE WHEN F.SlotKind = 'SPECIAL' THEN 1 ELSE 0 END) AS SpecialRegs,
       SUM(CASE WHEN F.StartTime < '12:00' THEN 1 ELSE 0 END) AS MorningRegs,
       SUM(CASE WHEN F.StartTime >= '12:00' AND F.StartTime < '17:00' THEN 1 ELSE 0 END) AS NoonRegs,
       SUM(CASE WHEN F.StartTime >= '17:00' THEN 1 ELSE 0 END) AS EveningRegs,
       SUM(R.PaidAmount) AS TotalPaid
FROM (SELECT T.UserID,
             CASE WHEN TIMESTAMPDIFF(YEAR, T.BirthDate, CURDATE()) <= 25 THEN '0-25'
                  WHEN TIMESTAMPDIFF(YEAR, T.BirthDate, CURDATE()) <= 35 THEN '26-35'
                  WHEN TIMESTAMPDIFF(YEAR, T.BirthDate, CURDATE()) <= 45 THEN '36-45'
                  WHEN TIMESTAMPDIFF(YEAR, T.BirthDate, CURDATE()) <= 55 THEN '46-55'
                  ELSE '56+'
             END AS AgeGroup
      FROM Trainees AS T) AS A JOIN Registrations AS R
     ON A.UserID = R.TraineeID
     JOIN FixedSlots AS F
     ON R.SlotID = F.SlotID
WHERE R.CancelledAt IS NULL
      AND R.WorkoutDate < CURDATE()
GROUP BY A.AgeGroup
ORDER BY A.AgeGroup;
