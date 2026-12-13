# Original inputs

The numbered folders contain the final specifications, assets and untouched starter. Past Architecture and Past Design are historical. Some large PDFs are stored as numbered binary parts in parts/ to fit upload limits. From the root of a fresh checkout run

```sh
python restore_sources.py ../original-project
```

Use a new destination. The script checks SHA-256 for every input against docs/source-manifest.csv. Open the restored PDFs from that destination. The mobile design is under 3_Final_Design and the complete architecture is under 5_Final_Architecture. Do not edit the archived starter. Develop in app/, server/, db/ and training/.
