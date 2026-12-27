# Runs inside a container. Usage: probe.sh <aws-ip> <host-ip:port>
# Prints one line per target: "<target> open" or "<target> blocked".
tcp() {
  if command -v nc >/dev/null; then timeout 4 nc -z -w 3 "$1" "$2" 2>/dev/null
  else timeout 4 bash -c 'exec 3<>"/dev/tcp/$0/$1"' "$1" "$2" 2>/dev/null; fi
}
lookup() { timeout 6 getent hosts "$1" >/dev/null; }
report() { name=$1; shift; if "$@"; then echo "$name open"; else echo "$name blocked"; fi; }

report emulator tcp floci 4566
report aws-dns lookup sts.ap-south-1.amazonaws.com
report aws-name tcp sts.ap-south-1.amazonaws.com 443
report aws-ip tcp "$1" 443
report internet-ip tcp 1.1.1.1 443
report internet-name tcp example.com 443
report laptop tcp "${2%:*}" "${2#*:}"
report docker-socket test -S /var/run/docker.sock
report aws-folder test -e "${HOME:-/root}/.aws"
