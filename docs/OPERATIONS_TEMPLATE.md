# Deployment Operations Template

复制本模板到你的私有运维仓库后再填写真实值。不要把填写后的版本提交回公开仓库。

## Environment

| Item | Value |
| --- | --- |
| Server | `server.example.com` |
| SSH user | `deploy-user` |
| Deployment directory | `/srv/workbuddy-gateway` |
| Compose file | `/srv/workbuddy-gateway/docker-compose.yml` |
| Public API URL | `https://api.example.com` |

## Access Check

```bash
ssh deploy-user@server.example.com
cd /srv/workbuddy-gateway
docker compose ps
```

## Deploy

```bash
cd /srv/workbuddy-gateway
git fetch --all --prune
git switch main
git pull --ff-only
docker compose build
docker compose up -d
docker compose ps
```

## Logs and Restart

```bash
cd /srv/workbuddy-gateway
docker compose logs --tail=200
docker compose restart
```

## Backup Checklist

Before a deployment, record the current commit and back up every persistent database and account-data directory to access-controlled storage. Verify that the backup can be listed and restored without printing credential contents.

## Rollback Checklist

1. Stop write traffic if data compatibility is uncertain.
2. Switch to the previously recorded Git commit.
3. Restore only the persistent data affected by the incident.
4. Rebuild and start the Compose services.
5. Verify health endpoints, logs and one authenticated request.
