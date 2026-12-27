#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
set -eu
umask 077
home=/var/lib/karabakom
setup() {
    java -cp 'lib/*' org.karabakom.setup.Setup "$1" --config-dir "$home"
}
if [ ! -f "$home/.demo-ready" ]; then
    java -cp 'lib/*' org.karabakom.registration.FirstStart "$home" manufacturing
    sed 's/^    bootstrap: true$/    bootstrap: false/' "$home/karabakom.yaml" > "$home/config.tmp"
    cat /seed/policy >> "$home/config.tmp"
    cp /seed/jwks "$home/public-keys.json"
    mv "$home/config.tmp" "$home/karabakom.yaml"
    setup apply
    setup verify
    java -cp 'lib/*' org.karabakom.persistence.StoreInitialization "$home"
    cp /seed/id "$home/.demo-ready"
fi
cmp "$home/.demo-ready" /seed/id
cmp "$home/public-keys.json" /seed/jwks
exec ./entrypoint.sh "$home" 8443 https
