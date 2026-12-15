#!/bin/sh
# Former name, kept until 1.1.6 at least (renamed in 1.1.4): runs sign-kit.sh.
exec sh "$(dirname "$0")/sign-kit.sh" "$@"
