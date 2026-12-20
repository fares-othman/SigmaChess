# Runtime layout

Run from the repository root with Python 3.12. Ship backend/, ai/ and database/ together. Use the [MySQL setup](../docs/mysql.md) for an empty database or apply upgrades with a separate migration account. Keep secrets outside Git. The training dependencies and source archives are unnecessary at runtime.

Run each process separately with the same database configuration.

```sh
python -m backend.upgrade
python -m uvicorn backend.api:app --host 127.0.0.1 --port 8000
python -m backend.deadlines
python -m backend.reviews
```

Generate the Flutter host using prepare_flutter.py as described in the [root guide](../README.md). Set API_URL to the deployed HTTPS origin when building the client. Test live WebSocket upgrades and account callbacks before public release. No production service is provisioned by this setup.
