#!/bin/sh
# Former name, kept until 1.1.6 at least (renamed in 1.1.4): runs restore-instance.sh.
exec sh "$(dirname "$0")/restore-instance.sh" "$@"
