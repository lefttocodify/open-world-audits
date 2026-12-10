# Spain's fixture

Ten norms of the collection of consolidated legislation of the Agencia Estatal Boletín Oficial del Estado, which a run reads without the text mirror and without the evidence store. CI runs them end to end, and the files the run generates under `Countries/ES` are committed.

Fuente de los datos: Agencia Estatal Boletín Oficial del Estado (<https://www.boe.es>). Each text is a consolidated text for information only ("texto consolidado de carácter meramente informativo"), not the text published in the Boletín Oficial del Estado. See [`NOTICE`](../../NOTICE).

- `sources/<norm>.xml` is the raw copy of one norm: the answer of the agency's open data API for it, `https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/<norm>`, in XML, byte for byte.
- `entries.jsonl` holds one norm entry for each, as contract `texts-norm-entry/1` of the text mirror gives it, without `raw_sha256`, which the run computes from the raw copy.

The entries stand in for the mirror's own, and were made from the metadata in each raw copy:

- `title`, `dated`, `published`, `in_force_from`, `updated` and `url` are its `titulo`, `fecha_disposicion`, `fecha_publicacion`, `fecha_vigencia`, `fecha_actualizacion` and `url_html_consolidada`.
- `status` is `repealed` where `estatus_derogacion` is S, with `fecha_derogacion` as `ended`; `annulled` where `estatus_anulacion` is S; `spent` where `vigencia_agotada` is S, with no end date, since the metadata gives none; and `in-force` otherwise.
- `rank` follows `rango`: a law, an organic law, and the decrees with the force of law are `statute`; a royal decree or a decree is `decree`; an order is `regulation`.

The ten were chosen to cover what the adapter reads: articles numbered in words and in digits, dispositions, numbers in ordinals, a statute approved in an annex, wordings that only record a repeal or an annulment, versions the publisher lists out of date order, references within a norm and between norms, a loop of two provisions, and norms that are repealed or spent.
