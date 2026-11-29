(* Line 1 Conveyor - Main Program (IEC 61131-3 Structured Text) *)
PROGRAM MAIN
VAR
    StartPB      AT %IX0.0 : BOOL;
    StopPB       AT %IX0.1 : BOOL;
    EStop        AT %IX0.2 : BOOL;   (* NC contact: TRUE = healthy *)
    JamSensor    AT %IX0.3 : BOOL;
    MotorRun     AT %QX0.0 : BOOL;
    AlarmLamp    AT %QX0.1 : BOOL;
    SpeedRef     AT %QW1   : INT;
    RunLatch     : BOOL;
    JamTimer     : TON;
END_VAR

(* Seal-in start/stop circuit with E-Stop permissive *)
RunLatch := (StartPB OR RunLatch) AND NOT StopPB AND EStop AND NOT JamTimer.Q;

(* Jam detection: sensor blocked for more than 3 s trips the line *)
JamTimer(IN := JamSensor, PT := T#3S);

MotorRun  := RunLatch;
AlarmLamp := JamTimer.Q OR NOT EStop;
SpeedRef  := 1200;  (* RPM setpoint, max 1500 per motor nameplate *)
END_PROGRAM
