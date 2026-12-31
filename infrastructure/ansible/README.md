# VPS Infrastructure as Code (Ansible)

Idempotent Ansible playbooks for bootstrapping an Ubuntu/Debian VPS and deploying the `Python-gRPC` Place 2 production stack (`compose.yaml` + `compose.prod.yaml` + `infrastructure/caddy/Caddyfile.external`).

## Setup

1. Copy the example inventory and variables:
   ```bash
   cp inventory/hosts.example.ini inventory/hosts.ini
   cp group_vars/all.yml.example group_vars/all.yml
   ```
2. Edit `inventory/hosts.ini` with your VPS IP/user and `group_vars/all.yml` with your domain and strong PostgreSQL password (`hosts.ini` and `all.yml` are gitignored).
3. Install the `community.general` collection (for `ufw`):
   ```bash
   ansible-galaxy collection install community.general
   ```

## Usage

From `infrastructure/ansible/`:

```bash
# 1. One-time VPS bootstrap (Docker Engine, Compose v2, UFW firewall, /opt/python-grpc)
ansible-playbook playbooks/bootstrap.yml

# 2. Deploy or update the production stack (Compose + Caddy HTTPS + health check)
ansible-playbook playbooks/deploy.yml
```
