#!/bin/sh
# Create (or refresh) the TLS certificates in ./certs.
#
#   sh scripts/make_certs.sh              # from the repo root
#   sh scripts/make_certs.sh 10.0.0.5     # also add extra IPs/names
#
# The CA (certs/ca.crt + ca.key) is created once and then reused, so phones
# that already trust it keep working. The server certificate is re-issued on
# every run and covers every address the laptop can get on an iPhone
# Personal Hotspot (172.20.10.1-14), so a changed IP no longer breaks it.
# It also covers the Mac-hotspot address, localhost and this machine's
# .local name. Extra IPs or host names can be passed as arguments.
set -eu

cd "$(dirname "$0")/.."
mkdir -p certs
cd certs

if [ -f ca.key ] && [ -f ca.crt ]; then
    echo "Reusing existing CA (certs/ca.crt) - phones that trust it stay trusted."
else
    echo "Creating a new local CA (certs/ca.crt). Every scanning phone must trust it once."
    openssl genrsa -out ca.key 4096 2>/dev/null
    openssl req -x509 -new -nodes -key ca.key -sha256 -days 3650 \
        -out ca.crt -subj "/CN=LocalDevCA"
fi

# This machine's mDNS name, e.g. huangbook.local
if command -v scutil >/dev/null 2>&1; then
    LOCAL_NAME="$(scutil --get LocalHostName 2>/dev/null || hostname).local"
else
    LOCAL_NAME="$(hostname)"
fi
case "$LOCAL_NAME" in
    *.local.local) LOCAL_NAME="${LOCAL_NAME%.local}" ;;
    *.local) ;;
    *) LOCAL_NAME="${LOCAL_NAME}.local" ;;
esac

{
    echo "[req]"
    echo "distinguished_name = req_distinguished_name"
    echo "[req_distinguished_name]"
    echo "[v3_req]"
    echo "basicConstraints = CA:FALSE"
    echo "keyUsage = digitalSignature, keyEncipherment"
    echo "extendedKeyUsage = serverAuth"
    echo "subjectAltName = @alt_names"
    echo "[alt_names]"
    echo "DNS.1 = localhost"
    echo "DNS.2 = ${LOCAL_NAME}"
    echo "IP.1 = 127.0.0.1"
    echo "IP.2 = 192.168.2.1"
    i=1
    while [ "$i" -le 14 ]; do
        echo "IP.$((i + 2)) = 172.20.10.$i"
        i=$((i + 1))
    done
    dns=3
    ip=17
    for extra in "$@"; do
        case "$extra" in
            *[!0-9.]*) echo "DNS.$dns = $extra"; dns=$((dns + 1)) ;;
            *)         echo "IP.$ip = $extra";   ip=$((ip + 1)) ;;
        esac
    done
} > san.cnf

openssl genrsa -out server.key 2048 2>/dev/null
openssl req -new -key server.key -out server.csr -subj "/CN=${LOCAL_NAME}"
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
    -out server.crt -days 365 -sha256 -extfile san.cnf -extensions v3_req 2>/dev/null

echo
echo "Server certificate written to certs/server.crt (valid 365 days). It covers:"
openssl x509 -in server.crt -noout -ext subjectAltName 2>/dev/null \
    || openssl x509 -in server.crt -noout -text | grep -A1 "Subject Alternative Name"
echo
echo "Restart the server (python run.py) to pick it up."
