# Evidence import

`python -m ingest.recalls --out DIR` downloads the [Transport Canada recall file](https://open.canada.ca/data/en/dataset/1ec92326-47ef-4110-b7ca-959fab03f96d) and writes three files:

- `recalls.json` holds the cleaned recalls and their vehicles.
- `manifest.json` records the source, licence, checksum, retrieval time, row counts, rejection reasons and coverage.
- `vehicles.json` lists every make, model and year the file mentions. The chat uses it to recognize car names.

The [Recall snapshot workflow](../.github/workflows/ingest.yml) does this on GitHub and keeps the files for 14 days. To update the app, download them, copy `vehicles.json` to `data/` and run:

```sh
python -m ingest.seed recalls.json > data/recalls.sql
```

`data/makes.json` is written by hand. It lists the supported makes and each manufacturer’s Canadian VIN check. A make has no link when no official page could be confirmed.

## Rules

- **Scope:** every recall for cars, SUVs, light trucks, vans and minivans from model year 2008. Brake recalls, and recalls whose text mentions an ignition coil, spark plug or misfire, are tagged so the chat can answer brake questions.
- **Same data, same version:** the version is a hash of the cleaned records, so repeating an import changes nothing.
- **Model names match exactly:** an Elantra GT recall is not shown for an Elantra. The answer names similar listings so the driver can choose.
- **Replaced recalls:** a vehicle is removed from an old recall only when the newer recall lists that same vehicle.
- **Nothing disappears silently:** every source row is counted as accepted, duplicate, replaced, out of scope or rejected.
- **Rollback:** each import is stored as a complete version, and one pointer selects the current one.

## Limits

Converted vehicles, such as accessible vans filed under the conversion company, are stored but cannot be looked up in the chat.

A match is for the model and year only. It does not show whether a specific vehicle is affected or has been repaired, and no match does not mean there are no recalls.

Contains information licensed under the [Open Government Licence – Canada](https://open.canada.ca/en/open-government-licence-canada).
