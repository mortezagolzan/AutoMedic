# Evidence import

`python -m ingest.recalls --out DIR` downloads the [Transport Canada recall file](https://open.canada.ca/data/en/dataset/1ec92326-47ef-4110-b7ca-959fab03f96d) and writes two files:

- `recalls.json` holds the cleaned recalls and their vehicles.
- `manifest.json` records the source, licence, checksum, retrieval time, row counts, rejection reasons and coverage.

The [Recall snapshot workflow](../.github/workflows/ingest.yml) does this on GitHub and keeps both files for 14 days. The full snapshot is not loaded into any database.

The app uses a smaller part, `data/recalls.sql`, which holds only Hyundai Elantra models. To update it, download the workflow’s `recalls.json` and run:

```sh
python -m ingest.seed recalls.json HYUNDAI ELANTRA > data/recalls.sql
```

## Rules

- **Scope:** brake recalls, and recalls whose text mentions an ignition coil, spark plug or misfire. Cars, SUVs, light trucks, vans and minivans from model year 2008.
- **Same data, same version:** the version is a hash of the cleaned records, so repeating an import changes nothing.
- **Model names match exactly:** an Elantra GT recall is not shown for an Elantra.
- **Replaced recalls:** a vehicle is removed from an old recall only when the newer recall lists that same vehicle.
- **Nothing disappears silently:** every source row is counted as accepted, duplicate, replaced, out of scope or rejected.
- **Rollback:** each import is stored as a complete version, and one pointer selects the current one.

## Limits

A match is for the model and year only. It does not show whether a specific vehicle is affected or has been repaired, and no match does not mean there are no recalls.

Contains information licensed under the [Open Government Licence – Canada](https://open.canada.ca/en/open-government-licence-canada).
