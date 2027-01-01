# 2-Site Infrastructure as Code (Ansible)

Idempotent Ansible roles and playbooks for bootstrapping Ubuntu/Debian hosts and deploying the `multi-building-energy-grpc` 2-site production stacks:
- **Place 1 (`[onsite]`)**: Building LAN server (`mqtt-broker`, `onsite-postgres`, `onsite-migrate`, `onsite-fastapi`, `onsite-frontend`, `onsite-caddy`).
- **Place 2 (`[external]`)**: External Cloud VPS (`external-postgres`, `external-migrate`, `external-service`, `external-frontend`, `external-caddy`).

## Structure

- `roles/docker_host/`: Installs Docker Engine, Compose v2, configures UFW firewall (`open_ports` per group), and creates `deploy_path`.
- `roles/compose_site/`: Copies `compose.yaml`, `compose.prod.yaml`, and the site `Caddyfile`, renders `.env`, pulls/starts only that site's services, and verifies `/health/ready`.

## Setup

1. Copy the example inventory and group variables (`hosts.ini`, `all.yml`, `onsite.yml`, `external.yml` are gitignored):
   ```bash
   cp inventory/hosts.example.ini inventory/hosts.ini
   cp group_vars/all.yml.example group_vars/all.yml
   cp group_vars/onsite.yml.example group_vars/onsite.yml
   cp group_vars/external.yml.example group_vars/external.yml
   ```
2. Edit `inventory/hosts.ini` with your Place 1 LAN IP and Place 2 VPS IP, and customize `group_vars/*.yml` with your domains and PostgreSQL passwords.
3. Install the `community.general` collection (for `ufw`):
   ```bash
   ansible-galaxy collection install community.general
   ```

## Usage

From `infrastructure/ansible/`:

```bash
# 1. Bootstrap Docker + UFW firewall on both Place 1 and Place 2
ansible-playbook playbooks/bootstrap.yml

# 2. Deploy Place 1 (Building LAN server)
ansible-playbook playbooks/deploy_onsite.yml

# 3. Deploy Place 2 (External Cloud VPS)
ansible-playbook playbooks/deploy_external.yml
```
