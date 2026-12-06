#!/usr/bin/env python3
# tools/gh_secret.py — imposta un secret Actions su un repo GitHub.
# Uso:  gh_secret.py <repo owner/name> <NOME_SECRET> <valore-o-file-con-valore>
#   (se il 3o argomento e' un path esistente, legge il file)
# Cifratura: crypto_box_seal (libsodium) + base64 standard, come richiesto dai docs
# GitHub "Encrypting secrets for the REST API".
# Auth: token da `gh auth token`. Richiede pynacl (venv /tmp/ghsec_venv).
import base64, json, os, sys
import urllib.request
from nacl.bindings import crypto_box_seal

def gh_api(path, token, method="GET", body=None):
    req = urllib.request.Request(
        "https://api.github.com/" + path,
        method=method,
        headers={
            "Authorization": "token " + token,
            "Accept": "application/vnd.github+json",
            "User-Agent": "gh_secret.py",
        },
        data=body,
    )
    return urllib.request.urlopen(req).read()

def main():
    repo, name, val = sys.argv[1], sys.argv[2], sys.argv[3]
    if os.path.isfile(val):
        val = open(val, "rb").read()
    token = os.popen("gh auth token").read().strip()
    if not token:
        sys.exit("Nessun token gh")

    keydata = json.loads(gh_api("repos/%s/actions/secrets/public-key" % repo, token))
    pub = base64.b64decode(keydata["key"])  # 32 byte X25519
    data = val if isinstance(val, bytes) else str(val).encode()
    sealed = crypto_box_seal(data, pub)
    encrypted = base64.b64encode(sealed).decode()  # base64 standard con padding

    body = json.dumps({"encrypted_value": encrypted, "key_id": keydata["key_id"]}).encode()
    gh_api("repos/%s/actions/secrets/%s" % (repo, name), token, method="PUT", body=body)
    print("Secret %s impostato su %s" % (name, repo))

if __name__ == "__main__":
    main()
