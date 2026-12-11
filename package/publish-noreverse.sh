#!/bin/bash
# cockpit-avahi: pubblica le entry no-reverse di /etc/avahi/hosts con
# avahi-publish-address -R (no PTR, no collision check inverso — issue 28).
# Chiamato da systemd come ExecStart di cockpit-avahi-noreverse.service
# (oneshot, RemainAfterExit, PartOf=avahi-daemon: segue il daemon).
# Ogni entry = un loop wrapper in BACKGROUND (issue 37) che rilancia
# avahi-publish-address se il processo muore (flap di rete, collisione,
# ecc.): prima non c'era watchdog e una volta morto restava morto.
# I wrapper vivono nel cgroup della unit → muoiono tutti allo stop/restart
# della unit e i nuovi ripartono da soli (PartOf). Log: journal di questa
# unit (stdout/stderr); i processi avahi-publish-address loggano lì pure
# da soli. Sempre exit 0 (best effort: gli errori per entry sono nel journal).
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:$PATH
HOSTS=${AVAHI_COCKPIT_HOSTS:-/etc/avahi/hosts}
MARKER="#cockpit-avahi-noreverse"
TAG="cockpit-avahi-noreverse"
RETRY_DELAY=5   # secondi tra un avvio e l'altro del processo -R (issue 37)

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

# $1=nome $2=ip: lancia avahi-publish-address e lo rilancia se muore.
# Un exit pulito (rc=0) succede solo se il client viene disconnect dal
# daemon: in ogni caso si riprova sempre, con un ritardo fisso per non
# spammare il journal in caso di errore permanente (es. collisione).
publish_loop() {
    local name=$1 ip=$2 rc
    while :; do
        avahi-publish-address -R "$name" "$ip"
        rc=$?
        echo "$TAG: $name exited (rc=$rc), retrying in ${RETRY_DELAY}s"
        sleep "$RETRY_DELAY"
    done
}

entries_list=()   # "nome|pid" dei wrapper (lista: i nomi duplicati non si sovrascrivono)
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
    publish_loop "$name" "$ip" &
    entries_list+=("$name|$!")
    count=$((count + 1))
done < <(grep -F "$MARKER" "$HOSTS" 2>/dev/null)

if [ "$count" -eq 0 ]; then
    echo "$TAG: no no-reverse entries, nothing to do"
    exit 0
fi

sleep 2   # lascia partire i wrapper e beccare chi muore all'avvio (es. syntax error)
for e in "${entries_list[@]}"; do
    name=${e%%|*}; pid=${e##*|}
    if kill -0 "$pid" 2>/dev/null; then
        echo "$TAG: OK $name (wrapper pid $pid)"
    else
        echo "$TAG: FAILED $name (wrapper exited at startup, see journal above)"
    fi
done
exit 0
