# WB-10 sortie cross-check

- Role: Investigator. Reviewed revision: 1a4cae26515409c57628db483bb87c3ccd67faae.
- Verdict: the local Petrovich logs support a limited range check. The starts and ends of detection opportunities cannot be reconstructed, so timing and miss acceptance rely on the controlled comparisons.

## Evidence

- The ignored body-layer sortie logs have 17 filename-paired trace and belief-truth files. Three traces contain data, totaling 8,238 unaided candidate rows. Each nonempty file has exactly one distinct recorded simulation timestamp, despite repeated polls. The diagnostic rows carry no build revision.
- Count an opportunity candidate once per trace file, object ID and simulation timestamp. The 869 resulting candidate samples include 583 player-bubble rejections, 250 gaze rejections, 30 terrain LOS rejections and 6 admissions. Live LOS is unknown for 723, blocked for 96 and clear for 50. Of the 50 clear candidates, 44 failed gaze and 6 were admitted and emitted. The 44 gaze rejections are outside the comparable unobstructed spotting set. There are zero observed comparable misses in these files, which cannot establish a miss rate.
- Use the first row with a non-null observation ID per trace and object. All six emitted samples join to the paired belief-truth row on simulation time, object ID and contact ID. The two emitting trace files have identical sets of object ID, type, true bearing and range, gate outcome and live LOS, including the three emitted geometries. Those three geometries span 813–998 m, with a median of 858 m, rounded to the nearest metre. The six file/object hits are repeated geometry. The elapsed time at first logged emission is 0 s relative to the first logged candidate row because recorded time never advances within a file. Real elapsed time to first detection is unmeasured.

## Decision and next action

- The user accepted controlled offline comparisons plus this limited sortie check. Use the three detection geometries as descriptive context. Use the controlled baseline for range, timing, miss and CPU acceptance, and keep the raw logs local.
