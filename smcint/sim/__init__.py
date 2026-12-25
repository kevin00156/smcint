"""The simulator of Sysmac Studio, reached through its own OPC UA server
(SPEC 6.7, D21 to D23).

    smcint sim read  LS1 Programs.Comp.p106.autoStep
    smcint sim write LS1=TRUE AI1=2000
    smcint sim trace LS1 SV6 Programs.Comp.p106.servo.ActPos --period 0.05
                     --duration 60 --out cycle.tsv

The server is the IDE's: Simulation > Use OPC UA Server of the Simulator,
while a simulation runs (SPEC 9.1 F95). smcint attaches to it and starts
nothing. It speaks the binary protocol itself with the standard library,
which is why it takes only the security policy None and an anonymous user
(D21), and it refuses any server that is not that simulator's (D22).

wire.py is the encoding, client.py the conversation, values.py what a value
is as text, trace.py the recording. Nothing here imports the rest of
smcint, and nothing here touches a project or an IDE.
"""
