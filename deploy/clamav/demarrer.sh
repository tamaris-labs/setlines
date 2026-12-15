#!/bin/sh
# Former name, kept until 1.1.6 at least (renamed in 1.1.4): runs start.sh. On the host only: the
# compose of 1.1.4 mounts start.sh itself as the container's entry point.
exec sh "$(dirname "$0")/start.sh" "$@"
