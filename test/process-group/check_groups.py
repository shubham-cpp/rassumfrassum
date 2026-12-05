"""Each server leads its own process group, in rass's session.

Usage: check_groups.py PIDFILE...  (rass's pid is $RASS_PID)"""

import os
import sys

rass = int(os.environ['RASS_PID'])
for pid_file in sys.argv[1:]:
    with open(pid_file, encoding='ascii') as f:
        pid = int(f.read().split()[0])
    pgid, sid = os.getpgid(pid), os.getsid(pid)
    print(
        f'{pid_file}: pid {pid} pgid {pgid} sid {sid}; rass pgid {os.getpgid(rass)} sid {os.getsid(rass)}'
    )
    assert pgid == pid, f'{pid}: pgid {pgid}, want its own group'
    assert pgid != os.getpgid(rass), f'{pid}: in rass\'s process group'
    assert sid == os.getsid(rass), f'{pid}: session {sid} differs from rass\'s'
