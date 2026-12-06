#!/bin/bash
# cockpit-avahi: pubblica le entry no-reverse di /etc/avahi/hosts con
# avahi-publish-address -R (no PTR, no collision check inverso — issue 28).
# Chiamato da systemd come ExecStart di cockpit-avahi-noreverse.service
# (oneshot, RemainAfterExit, PartOf=avahi-daemon: segue il daemon).
# Ogni entry = un processo in BACKGROUND: vivono in parallelo, dentro il
# cgroup della unit → muoiono tutti allo stop/restart della unit e i nuovi
# ripartono da soli (PartOf). Log: journal di questa unit (stdout/stderr);
# i processi avahi-publish-address loggano lì pure da soli.
# Sempre exit 0 (best effort: gli errori per entry sono nel journal).
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:$PATH
HOSTS=${AVAHI_COCKPIT_HOSTS:-/etc/avahi/hosts}
MARKER="#cockpit-avahi-noreverse"
TAG="cockpit-avahi-noreverse"

if [ ! -r "$HOSTS" ]; then
    echo "$TAG: hosts file $HOSTS missing, nothing to do"
    exit 0
fi
if ! command -v avahi-publish-address >/dev/null 2>&1; then
    echo "$TAG: avahi-publish-address not found (avahi 0.9+ with --no-reverse needed)"
    exit 0
fi

# $1 sembra un IP? (riga nostra: sempre "IP nome", mai l'opposto)
ip_ok() {
    case $1 in
        *:*) return 0 ;;            # IPv6
    esac
    local IFS=. o x
    local -a o
    read -ra o <<< "$1"
    [ ${#o[@]} -eq 4 ] || return 1
    for x in "${o[@]}"; do
        [[ $x =~ ^[0-9]+$ ]] || return 1
    done
    return 0
}

declare -A pids
count=0
while IFS= read -r line; do
    # riga: "#cockpit-avahi-noreverse IP nome" (commento per avahi) → tolto
    # il marker resta "IP nome"
    rest=${line#*"$MARKER"}
    set -- $rest
    if [ $# -ne 2 ]; then
        echo "$TAG: malformed line (skipped): $line"
        continue
    fi
    ip=$1; name=$2
    if ! ip_ok "$ip"; then
        echo "$TAG: not 'IP name' (skipped): $line"
        continue
    fi
    avahi-publish-address -R "$name" "$ip" &
    pids[$name]=$!
    count=$((count + 1))
done < <(grep -F "$MARKER" "$HOSTS" 2>/dev/null)

if [ "$count" -eq 0 ]; then
    echo "$TAG: no no-reverse entries, nothing to do"
    exit 0
fi

sleep 2   # lascia partire i processi e beccare chi muore all'avvio (es. collision reale)
for name in "${!pids[@]}"; do
    pid=${pids[$name]}
    if kill -0 "$pid" 2>/dev/null; then
        echo "$TAG: OK $name (pid $pid)"
    else
        echo "$TAG: FAILED $name (process exited at startup, see journal above)"
    fi
done
exit 0
