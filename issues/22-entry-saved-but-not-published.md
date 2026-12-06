# 22 - Entry salvata ma non pubblicata (debug)

Stato: IN DEBUG — in attesa dei log dalla VM.

## Sintomo
Dopo v24 gli entry si salvano (con e senza IP, con e senza type) ma non vengono
pubblicati: `ping <nome>.local` da un'altra macchina della rete non risponde.
TEST CRUCIALE dell'utente: un publish temporaneo via comando (`avahi-publish`,
in memoria, perso al reset del servizio) HA FUNZIONATO → daemon vivo, rete OK.
Il problema è nel percorso file → daemon.

## Cosa scrive il backend (v24)
- name+IP (senza type): riga `<ip> <nome>.local` esatta in `/etc/avahi/hosts`
- type presente: `/etc/avahi/services/cockpit-avahi-<slug>.service`
- state: `/etc/avahi/cockpit-avahi.json`
- dopo ogni save: `systemctl reload avahi-daemon` (SIGHUP → static_hosts_load
  + reload di /etc/avahi/services, verificato nel source di main.c)

## Verifiche fatte (candidati escludibili dai log)
1. `use-ipv4`/`use-ipv6` in `avahi-daemon.conf`: se l'utente li ha spenti nelle
   Settings, un IP IPv4 non viene pubblicato (A record saltato).
2. Riga hosts malformata (es. IP mancante ma riga scritta lo stesso — v24
   scrive solo se ip non vuoto; da confermare il file).
3. File .service non letto dal daemon (naming, permessi, XML).
4. Daemon in failed state (era successo con issue 19: config corrotta).

## Comandi da far girare sull'utente (in ordine)
```
systemctl status avahi-daemon
grep -E '^\s*(use-ipv[46]|disable-|publish-|allow-)' /etc/avahi/avahi-daemon.conf
cat /etc/avahi/hosts
ls -l /etc/avahi/services/ && cat /etc/avahi/services/cockpit-avahi-*.service
cat /etc/avahi/cockpit-avahi.json
sudo journalctl -xeu avahi-daemon --since '-15 min' | tail -40
avahi-browse -a | grep -i <nome>
```
`avahi-browse` è la prova decisiva: se l'entry NON compare, il daemon non sta
pubblicando (guarda il journal per il motivo); se compare, il problema è sul
lato client (resolver mDNS del PC che fa ping).

## Retest manuale esatto (stessi file scritti dal backend)
MODE hosts (name+IP) — usa IP e nome reali della VM:
```
echo "192.168.x.x testavahi.local" | sudo tee -a /etc/avahi/hosts
sudo systemctl reload avahi-daemon
# da un'altra macchina della rete:
ping testavahi.local
```
MODE service (name+type):
```
sudo tee /etc/avahi/services/cockpit-avahi-testavahi.service <<'EOF'
<?xml version="1.0" standalone='yes'?>
<!DOCTYPE service-group SYSTEM "avahi-service.dtd">
<service-group>
  <name>testavahi</name>
  <service>
    <type>_http._tcp</type>
    <port>80</port>
  </service>
</service-group>
EOF
sudo systemctl reload avahi-daemon
# da un'altra macchina: ping testavahi.local (e/o avahi-browse)
```

## Interpretazione
- Retest manuale OK, plugin KO → diff dei file (backend ha scritto male).
- Retest manuale KO → config del daemon (punto 1) o journal.

## Esito
(da compilare con i log)
