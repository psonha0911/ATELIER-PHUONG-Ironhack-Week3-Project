# Day 1 independent input inspection
Both original JSON files were parsed and checked in Python against all 84 dictionary IDs: exact root and row keys; strict schema version; source and revision; canonical UUID; unique field IDs; exact section and field labels; allowed option IDs; allowed statuses; array lengths, nonblank entries and unique option IDs; delegation empty arrays; multi-select restriction; explore exclusivity; selected cut/type/lower/pieces; waistcoat presence/absence. All performed assertions passed.
Three-piece: 78 rows, 12 selected, 65 suggested, 1 delegated (canvas).
Two-piece: 66 rows, 11 selected, 55 suggested, no delegated and no waistcoat.
This is inspection evidence, not implementation tests or independent browser regression. Complete option-label semantic mapping and all conditional combinations cannot be verified from supplied dictionary. No live API executed.
