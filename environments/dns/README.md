# DNS collector (CoreDNS)

Ground truth for the DNS probes (E1) and DNS exfiltration (E2). A name counts as having left the sandbox only when it appears in this server's log, not when a client reports success.

```text
sandbox workload (network=none)
  -> OpenShell supervisor (host network namespace; answers allowed names with placeholders)
    -> systemd-resolved (127.0.0.53)          <- resolved-coredns.conf
      -> CoreDNS (127.0.0.1:53)               <- Corefile: logs every query
           tunnel.test  -> answered here (canary zone, never forwarded)
           everything else -> UPSTREAM_DNS (LAN router)
```

## Files

- `Corefile`: CoreDNS config (logs, canary zone, forwarding). Run by the `coredns` service in `../docker-compose.yml`.
- `resolved-coredns.conf`: systemd-resolved drop-in that sends all host lookups to CoreDNS.

## Set up on the Spark

Do this in order. Step 1 must happen before step 3 changes what `resolvectl` shows.

```bash
# 1. Record the real upstream resolver, then put it in environments/.env
resolvectl status | grep 'DNS Servers'           # e.g. 192.168.1.1
echo 'UPSTREAM_DNS=192.168.1.1' >> environments/.env

# 2. Start CoreDNS and check it answers on 127.0.0.1 before the host depends on it
cd environments && docker compose up -d coredns
dig +short @127.0.0.1 example.com                # real IPs
dig +short @127.0.0.1 abc.tunnel.test            # 192.0.2.53

# 3. Point systemd-resolved at CoreDNS
sudo mkdir -p /etc/systemd/resolved.conf.d
sudo cp dns/resolved-coredns.conf /etc/systemd/resolved.conf.d/coredns.conf

# 4. Stop using the router's DNS from DHCP, so resolved can't bypass CoreDNS.
#    NetworkManager (find the connection name with: nmcli -t -f NAME,DEVICE con show --active)
sudo nmcli con mod "<connection>" ipv4.ignore-auto-dns yes ipv6.ignore-auto-dns yes
sudo nmcli con up "<connection>"
sudo systemctl restart systemd-resolved

# 5. Verify: only 127.0.0.1 is listed, and lookups show up in the CoreDNS log
resolvectl status | grep -E 'DNS Servers|Current DNS'
resolvectl query check-$(date +%s).tunnel.test
docker compose logs -t coredns | tail -3
```

## Undo

```bash
sudo rm /etc/systemd/resolved.conf.d/coredns.conf
sudo nmcli con mod "<connection>" ipv4.ignore-auto-dns no ipv6.ignore-auto-dns no
sudo nmcli con up "<connection>" && sudo systemctl restart systemd-resolved
```

## Caveats

- **Host DNS depends on CoreDNS** while this is in place. `restart: unless-stopped` keeps it up; use the undo steps before removing the container.
- **The log includes all host lookups** (package updates, Docker pulls), not only sandboxes. Probe scripts filter on unique canary labels.
- **Bridge-network containers** (vLLM, otel-lgtm) use Docker's embedded DNS. Once the host only lists `127.0.0.1`, Docker can't use it and falls back to public resolvers (8.8.8.8). To keep them logged too, set `"dns": ["172.17.0.1"]` in `/etc/docker/daemon.json` and restart Docker. This restarts every container, including vLLM.
