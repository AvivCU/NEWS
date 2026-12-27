Run python replay.py /private/data /private/supplement 2026-12-27 /private/new-run for a local comparison. Output includes two ledgers, differences, owner label hypotheses from current or prior year, review queue and a land-cost screen of 30 million ILS. No group inference or combined exposures from common names. Related evidence is not automatically independent.

To convert source exports run python import_feeds.py /private/manifest.json /private/supplement. It replaces the local events.csv only after the whole manifest validates. No online scraping. Each input maps raw field names to the normalized fields in README. Example manifest

    [
      {"path":"plants.csv","source":"plant","observed":"2026-12-01","columns":{"hp":"company_number","name":"company_name","ref":"facility_id","detail":"address"}},
      {"path":"products.json","keys":["records"],"source":"product","columns":{"hp":"hp","name":"company","observed":"observed","ref":"id","detail":"barcode"}}
    ]

Use strings for all identifiers. Keep the input exports and their permissions outside Git. Only supply attribution supported by source evidence. Do not pre-assign an entity to a parcel, trademark or barcode without verification.
