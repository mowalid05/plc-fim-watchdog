(* Line 1 Conveyor - Safety Interlocks *)
FUNCTION_BLOCK FB_SafetyInterlock
VAR_INPUT
    GuardDoorClosed : BOOL;
    LightCurtainOK  : BOOL;
    EStopHealthy    : BOOL;
END_VAR
VAR_OUTPUT
    SafeToRun : BOOL;
END_VAR

(* ALL permissives must be TRUE. Never bypass in production. *)
SafeToRun := GuardDoorClosed AND LightCurtainOK AND EStopHealthy;
END_FUNCTION_BLOCK
