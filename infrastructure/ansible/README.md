# Site & Central Infrastructure as Code (Ansible)

Idempotent Ansible roles and playbooks for bootstrapping Ubuntu/Debian hosts and deploying the `multi-building-energy-monitoring` (OyiVolt MBEM) Site & Central production stacks:
- **Site (`[site]`)**: Building LAN server (`mqtt-broker`, `site-postgres`, `site-migrate`, `site-service`, `site-frontend`, `site-caddy`).
- **Central (`[central]`)**: HQ / Multi-Building Platform (`central-postgres`, `central-migrate`, `central-service`, `central-frontend`, `central-caddy`).

## Structure

- `roles/docker_host/`: Installs Docker Engine, Compose v2, configures UFW firewall (`open_ports` per group), and creates `deploy_path`.
- `roles/compose_site/`: Copies `compose.yaml`, `compose.prod.yaml`, and the site `Caddyfile`, renders `.env`, pulls/starts only that site's services, and verifies `/health/ready`.

## Setup

1. Copy the example inventory and group variables (`hosts.ini`, `all.yml`, `site.yml`, `central.yml` are gitignored):
   ```bash
   cp inventory/hosts.example.ini inventory/hosts.ini
   cp group_vars/all.yml.example group_vars/all.yml
   cp group_vars/site.yml.example group_vars/site.yml
   cp group_vars/central.yml.example group_vars/central.yml
   ```
2. Edit `inventory/hosts.ini` with your Site LAN IP and Central server IP, and customize `group_vars/*.yml` with your domains and PostgreSQL passwords.
3. Install the `community.general` collection (for `ufw`):
   ```bash
   ansible-galaxy collection install community.general
   ```

## Usage

From `infrastructure/ansible/`:

```bash
# 1. Bootstrap Docker + UFW firewall on both Site and Central
ansible-playbook playbooks/bootstrap.yml

# 2. Deploy Site (Building LAN server)
ansible-playbook playbooks/deploy_site.yml

# 3. Deploy Central (HQ / Multi-Building Platform)
ansible-playbook playbooks/deploy_central.yml
```
