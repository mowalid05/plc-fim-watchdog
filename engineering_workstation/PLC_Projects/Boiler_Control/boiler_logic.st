(* Boiler Control - Pressure and burner management *)
PROGRAM BOILER
VAR
    DrumPressure   AT %IW10 : REAL;   (* bar *)
    BurnerEnable   AT %QX2.0 : BOOL;
    ReliefAlarm    AT %QX2.1 : BOOL;
END_VAR
VAR CONSTANT
    MAX_PRESSURE : REAL := 12.5;      (* bar - trip point, DO NOT RAISE *)
    HIGH_ALARM   : REAL := 11.0;
END_VAR

BurnerEnable := DrumPressure < MAX_PRESSURE;
ReliefAlarm  := DrumPressure >= HIGH_ALARM;
END_PROGRAM
