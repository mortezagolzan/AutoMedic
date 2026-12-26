# Milestone 1 on one Oracle ARM VM

This is an alternative that has not been deployed. The live demo uses [Render](render/README.md).

The deployment target is an Ubuntu ARM64 VM with Docker Engine and the Compose plugin. GitHub Actions builds both images. No compilation, external database, model API, container registry account or Git checkout is required on the VM.

## Provisioning

1. In the Oracle tenancy's **home region**, check the remaining [Always Free allocation](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm). Choose an eligible Ubuntu ARM image and a single `VM.Standard.A1.Flex`. Start with 1 OCPU, 6 GB RAM and a 50 GB boot disk if available. The tenancy-wide limits are 1,500 OCPU-hours, 9,000 GB-hours and 200 GB of combined boot and block storage. Check all existing usage and estimates. Stop if any resource would incur a charge. Capacity varies and Oracle can reclaim idle instances.
2. Use SSH key authentication. Restrict TCP 22 to the administrator's address. Permit TCP 80 and 443 to Caddy in the Oracle network and host firewall. Keep ports 8790–8792 closed. Point a DNS hostname you control at the public IP. Check any IPv6 record too. [Caddy](https://caddyserver.com/docs/automatic-https) obtains and renews HTTPS certificates. This setup assumes an available hostname.
3. Install [Docker Engine with Compose](https://docs.docker.com/engine/install/ubuntu/) and ensure curl, OpenSSL, unzip and sha256sum are available. Use one dedicated host directory per release. Docker access is privileged.

## Start from a reviewed release

Choose a successful [M1 run](https://github.com/mortezagolzan/AutoMedic/actions/workflows/m1.yml) for a trusted commit. Use a reviewed main build for production. Download **automedic-linux-arm64** within three days and verify the archive against the artifact digest in that run. Transfer the ZIP to the VM. In a new directory run the following, replacing the example hostname.

```sh
unzip automedic-linux-arm64.zip
sh start.sh chat.example.org
```

The script checks the packaged files, creates independent random service keys in a private `.env` on first start, loads the images, starts the stack and checks the public routes and database. Keep the generated file private. Reuse the directory and run `sh start.sh` to retry if DNS or certificate issuance is still pending. Visit `https://chat.example.org/AutoMedic/` and try the [two-turn example](../README.md). Run `docker compose ps` to inspect service health.

## Storage and rollback

- Caddy serves React and proxies only the coordinator API. Diagnosis and Knowledge have separate private Docker networks. Each Python container runs as an unprivileged user with one worker. Restarting those containers clears short-lived chat state. There is no durable conversation history.
- The D1 bulletin and search index matched the reviewed seed at migration time. The API image builds a database from that seed. Docker initializes the empty `evidence-v1` volume on first mount. Knowledge opens it read-only and validates the bulletin, index and search terms on startup. Stale or missing data blocks startup. No Cloudflare calls or credentials are used. Keep the original database until a live cutover has been verified.
- Keep the previous release and encrypted backups of the volume and Caddy state outside the VM. For a future evidence change, use a new volume version and keep the old volume for rollback. To roll back, return to the previous release directory and run `sh start.sh`. Compose uses the same project name across releases. Do not remove the volumes during an upgrade.
- The ARM job exercises HTTP on loopback. After provisioning, verify public TLS, DNS, ingress restrictions and observed VM load. A point-in-time CI memory reading does not establish production capacity.
