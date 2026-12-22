#!/bin/sh
# Entry point of the production image. Starts its command, Uvicorn, as the
# user and group the operator chooses with PUID and PGID, so the app can write
# to the operator's own folders. Rationale: engineering/production-image.md
# and engineering/data-locations.md.
#
# The image starts as root only to do this. The command always runs as a
# non-root user, with no supplementary groups, and replaces this script, so
# Uvicorn stays PID 1 and receives SIGTERM.
set -eu

log() {
    printf 'beets-ui: %s\n' "$*" >&2
}

# The image's own user, created in Dockerfile: the default user and group, and
# the owner of a new named volume mounted on a data area.
image_uid=$(id -u beets-ui)
image_gid=$(id -g beets-ui)

# Started as another user (`docker run --user`, or a platform that sets the
# user): that user cannot switch to another, so it runs the app itself.
if [ "$(id -u)" -ne 0 ]; then
    if [ -n "${PUID-}" ] || [ -n "${PGID-}" ]; then
        log "warning: PUID and PGID are ignored, because the container was started as uid $(id -u)"
    fi
    log "running as uid $(id -u) and gid $(id -g)"
    exec "$@"
fi

# Prints the id that variable $1 sets with value $2, or $3 if $2 is empty.
# Stops the container unless the value is a whole number from 1 to 2147483647.
# 0 is root, which the app never runs as.
id_from_variable() {
    if [ -z "$2" ]; then
        echo "$3"
        return
    fi
    digits=$2
    while [ "${digits#0}" != "$digits" ]; do
        digits=${digits#0}
    done
    case $digits in
        # All zeros, not only digits, or more digits than 2147483647 has.
        '' | *[!0-9]* | ???????????*) ;;
        *)
            if [ "$digits" -le 2147483647 ]; then
                echo "$digits"
                return
            fi
            ;;
    esac
    log "$1 must be a whole number from 1 to 2147483647, not '$2'"
    exit 1
}

uid=$(id_from_variable PUID "${PUID-}" "$image_uid")
gid=$(id_from_variable PGID "${PGID-}" "$image_gid")

# A new named volume on a data area starts as the image's folder: empty and
# owned by the image's user. Only a folder in that state is given to the
# chosen user, and only the folder itself. That includes a host folder in the
# same state, which cannot be told apart. A folder with anything in it, or
# with another owner (such as one Docker created as root), is left alone.
# The inbox is only ever read, and the image's folder is readable by anyone.
# If the owner cannot be changed (some network mounts refuse it even to
# root), the app still starts, and reports a folder it cannot write.
if [ "$uid:$gid" != "$image_uid:$image_gid" ]; then
    for area in "${BEETS_UI_CONFIG_DIR-}" "${BEETS_UI_MUSIC_DIR-}"; do
        if [ -n "$area" ] && [ -d "$area" ] && [ -w "$area" ] \
            && [ "$(stat -c %u "$area")" = "$image_uid" ] && [ -z "$(ls -A "$area")" ]; then
            if chown "$uid:$gid" "$area"; then
                log "gave the empty folder $area to uid $uid and gid $gid"
            else
                log "warning: could not give the empty folder $area to uid $uid and gid $gid"
            fi
        fi
    done
fi

log "running as uid $uid and gid $gid"
exec setpriv --reuid="$uid" --regid="$gid" --clear-groups -- "$@"
